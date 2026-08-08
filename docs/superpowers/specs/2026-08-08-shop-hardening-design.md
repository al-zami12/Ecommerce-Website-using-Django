# Design: correctness and security hardening for django_online_shop

Date: 2026-08-08
Status: approved

## Goal

Make the existing shop correct, secure, and runnable on current Python, without
adding shop features. Same product catalogue, same cart, same checkout flow —
but sound, tested, and able to start on Python 3.13.

Out of scope: inventory/stock, product search, pagination, order history pages,
shipping addresses, a real payment provider.

## Problems this addresses

Found by reading the codebase on 2026-08-08.

### Security

1. **Price tampering.** `orders/urls.py` routes `payment/<int:order_id>/<int:price>`
   and `orders.views.payment` charges that URL-supplied price. Any user can pay
   `1` for any order.
2. **Cross-request global state.** `orders.views` assigns module globals `amount`
   and `o_id` in `payment()` and reads them in `verify()`. Concurrent checkouts
   overwrite each other; `verify()` can mark an unrelated order paid, or raise
   `NameError` after a process restart.
3. **IDOR.** `detail`, `payment`, `verify` and `coupon_apply` look orders up by id
   alone. Any authenticated user can read, discount, or pay another user's order.
4. **Blanket permissions.** `accounts.models.User.has_perm` and
   `has_module_perms` return `True` for every user.
5. **Committed secrets and unsafe defaults.** Hardcoded `SECRET_KEY`,
   `DEBUG = True`, empty `ALLOWED_HOSTS`, a merchant id and a personal phone
   number in `orders/views.py`.
6. **State change over GET.** `cart_remove` is reachable as a plain link, so it
   carries no CSRF protection.

### Crashes and incorrect behaviour

7. `product_detail.html` uses `{% url 'login' %}`, and `shop.views.product_detail`
   uses `redirect('login')`. The name is namespaced as `accounts:login`, so the
   product page raises `NoReverseMatch` for every logged-out visitor.
8. `accounts/urls.py` declares `app_name = "account"` while the project includes
   it as `namespace='accounts'`.
9. `Product.slug` is not unique, so duplicate slugs make `product_detail` raise
   `MultipleObjectsReturned`.
10. The cart is never emptied after `order_create`, so a second checkout
    duplicates the order.
11. `Cart.clear()` raises `KeyError` when the session key is absent.
12. `Cart.add()` ignores the max of 9 that `Add2CartForm` enforces, because it
    accumulates across requests.
13. `coupon_apply` returns `None` when the form is invalid.
14. `ReviewAdmin.search_fields` references `user__username`, which this user
    model does not have.
15. `accounts/admin.py` uses Django's built-in `UserCreationForm`, which requires
    a `username` field, breaking "Add user" in the admin.
16. `orders/order.html` renders `order.coupon` and `order.get_discount`; neither
    exists, so the discount line never appears.
17. Registering with an existing email raises an unhandled `IntegrityError`.
    Registration also never runs the configured password validators.
18. `average_rating()` issues one query per product on the home page.
19. `get_absolut_url` is misspelled and is called with a set literal.
20. Prices are `IntegerField`, so `9.99` cannot be represented.

### Infrastructure

21. Django 3.2 reached end of life in April 2024 and cannot run on Python 3.13,
    which is the interpreter on this machine. Dependencies are unpinned.
22. `suds-py3` targets Zarinpal's retired SOAP gateway; `var_dump` is imported
    and unused.
23. No tests. No `STATIC_ROOT`. No database and no seed data, so a fresh clone
    shows an empty shop.

## Design

### 1. Runtime and configuration

Django 5.2 LTS, all dependencies pinned in `requirements.txt`, dev-only tools in
`requirements-dev.txt`. `suds-py3` and `var_dump` removed.

`settings.py` reads `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` and `DATABASE_URL`
through `django-environ`, defaulting to development values so `runserver` works
with no `.env` present. `.env.example` is committed; `.env` is ignored.

Also: add `STATIC_ROOT`, drop `USE_L10N` (removed in Django 5), delete the
commented-out Postgres block, and add a `PAYMENT_GATEWAY` dotted-path setting.

### 2. accounts

- `has_perm` and `has_module_perms` return `self.is_admin`.
- `app_name = 'accounts'`.
- Admin `add_form` uses the local `accounts.forms.UserCreationForm`.
- `MyUserManager.create_superuser` sets `is_admin` before the initial save.
- `UserRegistrationForm` validates that the email is unused, adds a confirm
  password field, and runs `django.contrib.auth.password_validation`.
- Login honours `?next=`; logout is POST-only.

### 3. shop

- `Product.slug` becomes `unique=True`.
- `get_absolut_url` renamed to `get_absolute_url` on both models, called with a
  list. Templates updated.
- `product_detail` handles GET and POST separately and redirects anonymous
  reviewers to `accounts:login?next=<path>`. Duplicate reviews are rejected via
  the existing `unique_together`, reported as a form error.
- `home` annotates `Avg('reviews__rating')` and prefetches `sub_categories`.
- `Product.price` and `OrderItem.price` become `DecimalField(max_digits=10,
  decimal_places=2)`.

### 4. cart

- `clear()` uses `session.pop(key, None)`.
- `add()` takes `override=False` and clamps the stored quantity to
  `Cart.MAX_QUANTITY = 9`, the same bound the form enforces.
- `__iter__` skips and prunes session entries whose product no longer exists.
- Prices are stored as decimal strings and rehydrated with `Decimal`.
- `cart_remove` requires POST; the template uses a button inside a CSRF form.
- An invalid `Add2CartForm` adds an error message before redirecting.

### 5. orders

- Module globals removed. `payment` takes only `<int:order_id>` and computes the
  amount from `order.get_total_price`.
- All four views resolve the order with
  `get_object_or_404(Order, id=order_id, user=request.user)`.
- `order_create` runs inside `transaction.atomic()`, snapshots each price from
  the `Product` row rather than the session, redirects back to the cart if it is
  empty, and clears the cart on success.
- `Order.coupon` foreign key added alongside the existing `discount` snapshot, so
  the discount line already written into `orders/order.html` renders.
- `coupon_apply` checks ownership, refuses paid orders, and always returns a
  redirect.

### 6. Payment

`orders/gateways.py` defines the interface:

```python
class PaymentGateway(Protocol):
    def start(self, order: Order, callback_url: str) -> str: ...   # redirect target
    def verify(self, request: HttpRequest) -> PaymentResult: ...
```

A `Payment` model records `order`, `amount` (snapshot at start), `token`,
`status`, `created`. `FakeGateway`, the default, creates a `Payment`, redirects
to an internal confirm page offering Pay and Cancel, and calls back with a
`django.core.signing` token. `verify` checks the signature, loads the matching
`Payment`, and marks the order paid inside a transaction. Re-verifying an
already-paid order is a no-op rather than an error, so a replayed callback is
harmless.

The gateway is resolved from the `PAYMENT_GATEWAY` setting, so a real provider
implements these two methods and nothing else in the app changes.

### 7. Seed data

`manage.py seed_demo` creates categories, products pointing at the images already
in `media/products/`, a demo customer, an admin, and a valid coupon. It is
idempotent: running it twice does not duplicate rows.

### 8. Tests

`pytest-django`, replacing the four empty `tests.py` stubs. Every defect above
that is observable through a view or a model gets a test that fails before the
fix:

- product page renders for an anonymous visitor (regression for #7)
- user B receives 404 on user A's order detail, payment, and coupon apply (#3)
- the charged amount comes from the order, not from request data (#1)
- two concurrent-style payment starts do not interfere (#2)
- cart clamps at 9, clears safely, prunes deleted products, totals correctly
- `order_create` empties the cart and refuses an empty one
- expired, inactive, and unknown coupons are rejected
- a second review by the same user is rejected
- registering a duplicate email shows a form error rather than raising
- `has_perm` is False for a non-admin user

## Verification

`manage.py check`, `makemigrations --check`, the full pytest suite, and a manual
`runserver` pass over home → product → cart → checkout → fake payment.

## Notes

This directory is not a git repository, so the design document is written but not
committed.
