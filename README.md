# django-online-shop

[![CI](https://github.com/al-zami12/Ecommerce-Website-using-Django/actions/workflows/ci.yml/badge.svg)](https://github.com/al-zami12/Ecommerce-Website-using-Django/actions/workflows/ci.yml)

A small but complete online shop built with Django: catalogue, search,
reviews, a session cart, coupons, stock control, order emails, and a checkout
that hands off to a pluggable payment gateway (SSLCOMMERZ included). The pages
are available in English and Bangla.

## Table of contents

* [Features](#features)
* [Technologies](#technologies)
* [Setup](#setup)
* [Demo data](#demo-data)
* [Customer accounts](#customer-accounts)
* [Orders and stock](#orders-and-stock)
* [Email](#email)
* [Languages](#languages)
* [Staff tools](#staff-tools)
* [Security](#security)
* [Running the tests](#running-the-tests)
* [Configuration](#configuration)
* [Deploying](#deploying)
* [Payments](#payments)
* [Project layout](#project-layout)
* [Credits](#credits)
* [License](#license)

## Features

* Product listing with category and sub-category filtering, search, sorting
  (name, price, newest, best rated) and 12 products a page
* Product pages with a photo gallery, sizes and colours, stock levels, star
  ratings, and reviews marked "Verified buyer" when the reviewer bought it
* Session-based cart, so anonymous visitors can shop before signing up
* Checkout that asks for a delivery address, snapshots prices, and reserves
  stock so two customers can never buy the last unit
* Order statuses (pending, paid, shipped, delivered, cancelled), cancelling
  unpaid orders, and admin actions to mark orders shipped or delivered
* Percentage coupons with validity windows; free orders complete without a
  payment step
* Redirect-and-return payment flow behind a swappable gateway interface, with
  SSLCOMMERZ's server-to-server notifications (IPN)
* Emails for password reset, payment receipts and shipping
* PDF invoices for paid orders
* A sales dashboard for staff
* English and Bangla, switchable from the footer
* Custom user model authenticating by email instead of username, with login
  rate limiting
* A "My Account" section per customer: order history, wishlist, saved
  addresses, saved payment methods, their own reviews, personal details and
  password
* An admin panel at `/admin/` for products, orders, coupons and customers,
  linked from the navbar for staff only
* Prices shown in taka (৳), the currency the gateway charges in
* A sitemap, robots.txt, page descriptions and link previews for sharing

## Technologies

* Python 3.11+ (tested on 3.13)
* Django 5.2 LTS
* Pillow and sorl-thumbnail for product images
* ReportLab for PDF invoices
* django-environ for configuration
* WhiteNoise, gunicorn and PostgreSQL (psycopg 3) in production
* pytest-django, ruff and pre-commit for development

## Setup

Create and activate a virtual environment:

```shell
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
```

Install dependencies:

```shell
pip install -r requirements.txt
```

Create the database and run the server:

```shell
python manage.py migrate
python manage.py runserver
```

The site is now at http://127.0.0.1:8000/. No `.env` file is needed for local
development: every setting has a development default.

## Demo data

A fresh database has no products. To get a shop you can click through:

```shell
python manage.py seed_demo
```

That creates six products across four sub-categories, priced in taka, with
generated product images and a mix of stock levels (one sold out, one nearly).
It also creates a coupon and two accounts:

| Account | Email | Password |
| --- | --- | --- |
| Admin | `admin@example.com` | `demo-pass-4321` |
| Customer | `customer@example.com` | `demo-pass-4321` |

Log in as the admin and **Admin** and **Sales** links appear in the navbar.
Customers never see them, and the admin login refuses their accounts.

Coupon `WELCOME10` takes 10% off. The demo customer's account comes filled in:
a home address, a Visa card and a bKash wallet, two wishlist items and a review.
The command is idempotent: running it again resets the demo products and is
otherwise harmless.

Those passwords are public, so `seed_demo` refuses to run with `DEBUG` off. On a
demo server, `seed_demo --force` gives the accounts random passwords instead and
prints them once.

To create your own admin instead:

```shell
python manage.py createsuperuser
```

## Customer accounts

Logged-in customers get a **My Account** menu in the navbar, leading to
`/accounts/`:

| Page | What it holds |
| --- | --- |
| Overview | Counts, latest orders, default address and payment method |
| My orders | Every order with its items and status, and an invoice once paid |
| Wishlist | Products saved with the heart button on a product page |
| Addresses | Saved delivery addresses, one marked as default |
| Payment methods | Saved cards and bKash / Nagad / Rocket wallets, one default |
| My reviews | Every review the customer wrote, editable and deletable |
| Personal details | Name and phone, and pages for changing the email address and password |

A saved payment method stores **only the last four digits**, the card brand and
the expiry: enough for a customer to recognise it, never enough to charge it.
There is no field for a full card number or CVV, and the form refuses one. The
real card details are always typed on the payment provider's own page, which
keeps the shop out of PCI DSS scope.

Every address, payment method, wishlist entry and review is looked up through
the logged-in user, so another customer's id returns a 404. The design is in
`docs/superpowers/specs/2026-12-04-account-section-design.md`.

Forgotten passwords are reset by email from the "Forgot your password?" link on
the login page. After five wrong passwords for one email from one address, or
twenty from one address across any emails, logging in is locked for 15
minutes. The admin's login page shares the same count. Counts are kept in the
database, so they hold across every server process and survive a restart.

New customers get a link by email and open it before their first order, so nobody
can order, or hold stock, with an address that isn't theirs. Everything else works
straight away. Staff can tick "email confirmed" on a customer in the admin, and
`REQUIRE_CONFIRMED_EMAIL=False` turns the rule off.

The email address decides who can reset the password, so changing it takes the
current password and a link sent to the new address, and the old address is
told. The owner is also emailed whenever the password changes.

Other things that could be repeated by the hundred have hourly limits too: 5
reset emails to one person, 20 reset emails or 20 new accounts from one address,
and 10 wrong coupon codes per customer.

## Orders and stock

Checkout asks for a delivery address (a saved one can be picked, and a new one
saved) and creates an order in the **pending** state. Each order line keeps a
copy of the product's name, price and chosen options, so editing or hiding a
product later never changes an order. Products that have been ordered can't be
deleted, only hidden by unticking their status. The page of a hidden product
opens only for staff and for customers who ordered, reviewed or saved it.

| Status | Set by |
| --- | --- |
| Pending | Placing the order |
| Paid | The payment gateway confirming payment (or a 100% coupon) |
| Shipped | Staff, with the admin action "Mark selected paid orders as shipped" |
| Delivered | Staff, with the admin action "Mark selected shipped orders as delivered" |
| Cancelled | The customer (pending orders only), or `expire_orders` |

**Stock** is counted per product and shown on the product page. Placing an
order reserves the units with a single conditional database update, so two
customers racing for the last unit can't both get it. Cancelling an order puts
its units back.

So that nobody can take a product off sale without paying, a customer can have 3
unpaid orders at a time, and an unpaid order is cancelled after 2 hours
(`UNPAID_ORDER_HOURS`; the order page shows the time). If its payment was
started in the last hour it gets one hour more, in case the customer is still on
the gateway's page. A shopper meeting a sold-out product triggers this for that
product, and this command does it for all of them:

```shell
python manage.py expire_orders            # unpaid for longer than UNPAID_ORDER_HOURS
python manage.py expire_orders --hours 6
```

Run it on a schedule (cron, a systemd timer or your host's scheduler), so stock
shown in listings and on the dashboard stays right.

## Email

Without configuration, emails are printed to the console, which is enough to
see them during development. To send real mail, set `EMAIL_URL` in `.env`:

```shell
EMAIL_URL=smtp+tls://user:password@smtp.example.com:587
DEFAULT_FROM_EMAIL=Online Shop <shop@example.com>
```

The shop sends:

* a password reset link, when asked for, which works for an hour
* a notice when an account's password or email address is changed
* a link to confirm an email address, after signing up or changing it
* a receipt, when an order is paid (or a free order is confirmed)
* a shipping notice, when staff mark an order shipped

Order emails are sent only after the change is saved, and a mail server that is
down is logged without undoing the payment or the shipment.

## Languages

Visitors choose English or বাংলা from the footer, and new visitors get their
browser's language. The shop's own text is translated in
`locale/bn/LC_MESSAGES/django.po`; Django's own Bangla covers dates and form
errors. See `locale/README.md` to add or change a translation.

## Staff tools

Staff (users with `is_staff`) get two extra links in the navbar:

* **Admin**, the Django admin, for products (with their photos, sizes, colours
  and stock), orders, coupons and customers
* **Sales**, a dashboard of the last 30 days: revenue, paid orders, the
  average order, orders waiting to ship, revenue per day, the best sellers and
  the products running low

Any paid order has a PDF invoice at `/orders/<id>/invoice.pdf`, linked from
the order page and the customer's order list. Only the customer who placed the
order, or staff, can open it.

## Security

* **Unsafe settings stop the shop from starting** once `DEBUG` is off:
  see [Configuration](#configuration).
* **Logins, reset emails, sign-ups, coupon codes and payment checks are
  limited**, counted in the database: see [Customer accounts](#customer-accounts)
  and [Behind a proxy](#behind-a-proxy).
* **A Content-Security-Policy** (`django_online_shop/middleware.py`) lets pages run
  only the shop's own scripts and the exact Bootstrap and Font Awesome files it
  names. Inline scripts and styles don't work, so put them in
  `shop/static/shop/shop.js` and `shop.css`. If you add another payment gateway,
  add its address to `form-action` there, or Chrome will block the way to it.
* **Account, cart and order pages are not stored** by the browser, so the back
  button on a shared computer shows nothing after logging out.
* **Payments are confirmed with SSLCOMMERZ**, never taken from what the browser
  says: see [Payments](#payments).

## Running the tests

```shell
pip install -r requirements-dev.txt
pytest
```

The same file installs the development tools. Before committing:

```shell
ruff check .                     # lint (settings in pyproject.toml)
pre-commit install               # once per clone: run the checks on every commit
```

The pre-commit hooks run ruff, check YAML files, block files over 1 MB and
leftover conflict markers, and confirm the migrations match the models.

On GitHub, every push and pull request runs the same lint, the migrations
check, Django's deployment checks, `collectstatic` and the full test suite,
once on SQLite and once on PostgreSQL (`.github/workflows/ci.yml`). Dependabot
opens a pull request when a pinned package or a GitHub Action has a new
release.

## Configuration

Settings are read from the environment, falling back to development defaults.
Copy `.env.example` to `.env` to override any of them:

| Variable | Default | Notes |
| --- | --- | --- |
| `SECRET_KEY` | insecure dev key | Your own, at least 32 characters, once `DEBUG` is off. |
| `DEBUG` | `True` | Turning this off also enables HSTS, SSL redirect and secure cookies. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma separated. `*` is refused once `DEBUG` is off. |
| `DATABASE_URL` | local SQLite file | e.g. `postgres://user:pass@host:5432/db`. |
| `CURRENCY_CODE` / `CURRENCY_SYMBOL` | `BDT` / `৳` | What the gateway charges in, and what pages show. |
| `EMAIL_URL` | print to console | e.g. `smtp+tls://user:pass@smtp.example.com:587`. Must be set once `DEBUG` is off. |
| `REQUIRE_CONFIRMED_EMAIL` | `True` | New customers confirm their email address before their first order. |
| `DEFAULT_FROM_EMAIL` | `Online Shop <noreply@localhost>` | Sender of the shop's emails. |
| `UNPAID_ORDER_HOURS` | `2` | How long an unpaid order holds its stock before it is cancelled. |
| `TIME_ZONE` | `Asia/Dhaka` | Zone for dates shown to people; the database stores UTC. |
| `LOG_LEVEL` | `INFO` | How much the shop's own code logs. |
| `SERVE_MEDIA` | `False` | With `DEBUG` off, `True` makes Django serve product images. |
| `MEDIA_ROOT` | `media/` in the project | Where uploaded images are stored. |
| `SECURE_SSL` | on when `DEBUG` is off | HTTPS redirect, HSTS and secure cookies. |
| `BEHIND_HTTPS_PROXY` | `False` | Trust `X-Forwarded-Proto` from a proxy that ends HTTPS. |
| `CLIENT_IP_HEADER` | `X-Forwarded-For` behind a proxy, else empty | The header your host puts the visitor's address in. See [below](#behind-a-proxy). |
| `CSRF_TRUSTED_ORIGINS` | empty | e.g. `https://shop.example.com`. |
| `PAYMENT_GATEWAY` | `orders.gateways.FakeGateway` | Dotted path to the gateway class. |
| `SSLCOMMERZ_STORE_ID` / `SSLCOMMERZ_STORE_PASSWORD` | empty | Only for `SslcommerzGateway`. |
| `SSLCOMMERZ_SANDBOX` | `True` | `False` sends payments to the live gateway. |
| `ALLOW_TEST_PAYMENTS` | `False` | With `DEBUG` off, allows the fake gateway and the sandbox. Demo sites only. |

The defaults suit your own machine, not the internet, so with `DEBUG` off the
shop **refuses to start** and says what to fix if the secret key is missing or
public, every host is allowed, payments are only pretend, or email is not set up.
gunicorn also refuses to run with `DEBUG` on.

Before deploying, confirm the configuration with:

```shell
python manage.py check --deploy
```

## Deploying

### With Docker

First put these lines in a `.env` file (`.env.example` says how to make the key).
The last two are for trying the shop out: they allow the pretend payment page,
and print emails in the log (`docker compose logs web`) instead of sending them.

```shell
SECRET_KEY=your-own-long-random-key
ALLOW_TEST_PAYMENTS=True
EMAIL_URL=consolemail://
```

`docker compose up --build` then starts the shop under gunicorn with a PostgreSQL
database, on http://localhost:8000/. The container migrates the database when
it starts, and uploaded images live on a Docker volume. Then:

```shell
docker compose exec web python manage.py seed_demo --force   # optional demo shop, prints its passwords
docker compose exec web python manage.py createsuperuser
```

`docker-compose.yml` runs with `DEBUG` off but `SECURE_SSL=False`, so it works
over plain http on your own machine. On a real server, set `SECRET_KEY`,
`ALLOWED_HOSTS`, `POSTGRES_PASSWORD`, `SECURE_SSL=True` and the payment settings
in `.env`, point `EMAIL_URL` at a mail server, leave `ALLOW_TEST_PAYMENTS` out,
and put it behind HTTPS.

### On a server or a hosting platform

1. Install `requirements.txt` (it includes gunicorn and the PostgreSQL driver).
2. Set at least `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`, `DATABASE_URL`,
   [`EMAIL_URL`](#email) and the [payment settings](#sslcommerz). If the host ends HTTPS for you (Render, Railway, nginx), also
   set `BEHIND_HTTPS_PROXY=True` and `CSRF_TRUSTED_ORIGINS`.
3. On each deploy:

   ```shell
   python manage.py migrate
   python manage.py collectstatic --noinput
   gunicorn django_online_shop.wsgi:application --bind 0.0.0.0:8000
   ```

4. Schedule `python manage.py expire_orders` to run every hour.

WhiteNoise serves the static files (CSS and JavaScript). Product images are
served by Django when `SERVE_MEDIA=True`, which suits a single small server;
with more traffic, let nginx or cloud storage serve `MEDIA_ROOT`. Logs go to
the console, where gunicorn, Docker and hosting platforms collect them.

### Behind a proxy

Most hosts put a proxy in front of the shop, so every connection comes from the
proxy's address. The login limits count per visitor, so they need the visitor's
own address, which the proxy passes on in a header. `CLIENT_IP_HEADER` names it:

| Host | Value |
| --- | --- |
| Railway | `X-Real-IP` |
| Render | `CF-Connecting-IP` (Render doesn't document this, so do the check below) |
| Cloudflare in front of your site | `CF-Connecting-IP` |
| nginx or another single proxy | `X-Forwarded-For` (used when `BEHIND_HTTPS_PROXY=True`) |

Name only a header your host sets itself, since visitors can send made-up ones.
**Check it once after deploying:** log in with a wrong password, then look in the
log for `Failed login for ... from ...`. It should show your own public address.
If it shows the same address for everyone, one stranger's wrong guesses can lock
out all your customers.

## Payments

`orders/gateways.py` defines the whole contract between the shop and a payment
provider:

```python
start(order, callback_url) -> str            # where to send the customer
verify(request) -> PaymentResult             # did the provider confirm it?
```

`verify` deliberately does not touch the order. Marking an order paid happens
in one place, `orders.services.confirm_payment`, which locks the order row,
checks the amount, and treats an order that is already paid as nothing to do.
That keeps a replayed callback harmless and lets the browser's return and the
gateway's notification arrive in either order.

The default `FakeGateway` stands in for a real provider: rather than leaving the
site, the customer lands on a local page with Pay and Cancel buttons, and
pressing Pay signs the payment token and returns to the callback. That exercises
the real checkout path without any credentials.

To integrate a real provider, implement those two methods and point
`PAYMENT_GATEWAY` at your class. Nothing else in the app needs to change.

### SSLCOMMERZ

`SslcommerzGateway` is a real provider for Bangladesh (cards, bKash, Nagad and
internet banking). To use it, get free sandbox credentials from
https://developer.sslcommerz.com/registration/ and set in `.env`:

```shell
PAYMENT_GATEWAY=orders.gateways.SslcommerzGateway
SSLCOMMERZ_STORE_ID=your-store-id
SSLCOMMERZ_STORE_PASSWORD=your-store-password
SSLCOMMERZ_SANDBOX=True
```

The customer pays on SSLCOMMERZ's page and is posted back to
`/orders/sslcommerz/return/`. That view only forwards the ids to `verify`, which
asks SSLCOMMERZ's validation API about the payment and checks the transaction,
amount and currency against the stored attempt before marking the order paid.

SSLCOMMERZ also notifies `/orders/sslcommerz/ipn/` directly, server to server,
so a payment still counts if the customer closes the tab before being sent
back. The notification is believed only after the same validation API call,
and that call is made only for a payment the shop really started, at most 10 times
an hour each, so strangers can't keep the shop busy with made-up notifications.
The address is sent with each payment, so there's nothing to set up in the
SSLCOMMERZ panel, but it must be reachable from the internet. The tests in
`orders/test_sslcommerz.py` fake the API, so they need no credentials.

Two rules the gateway layer relies on, worth preserving in any implementation:

* The amount charged is always computed from the order on the server. It is
  never read from the URL, the form, or the session.
* Every order lookup is scoped to `request.user`.

## Project layout

```
accounts/   custom email-based user, login and its rate limit, password reset,
            and the My Account section (account_views.py)
shop/       categories, products (photos, options, stock), reviews, search,
            sitemap, the money filter and the seed_demo command
cart/       session cart (cart/utils/cart.py) and its views
orders/     checkout, orders, coupons, payments (services.py, gateways.py),
            emails, invoices, the sales dashboard and expire_orders
locale/     translations (Bangla)
templates/  base layout, navbar, error pages, robots.txt
docs/       design documents
.github/    CI workflow and Dependabot settings
Dockerfile, docker-compose.yml   container build and local production stack
```

## Credits

* [mongard](https://www.mongard.ir/courses/django-online-shop/)

## Contributors

* [MrRezoo](https://github.com/MrRezoo)

## License

Distributed under the MIT License. See [LICENSE](LICENSE) for more information.
