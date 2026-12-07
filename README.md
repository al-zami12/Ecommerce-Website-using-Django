# django-online-shop

A small but complete online shop built with Django: catalogue, categories,
reviews, a session cart, coupons, and a checkout that hands off to a pluggable
payment gateway.

## Table of contents

* [Features](#features)
* [Technologies](#technologies)
* [Setup](#setup)
* [Demo data](#demo-data)
* [Customer accounts](#customer-accounts)
* [Running the tests](#running-the-tests)
* [Configuration](#configuration)
* [Payments](#payments)
* [Project layout](#project-layout)
* [Credits](#credits)
* [License](#license)

## Features

* Product listing with category and sub-category filtering
* Product detail pages with star ratings and one review per customer
* Session-based cart, so anonymous visitors can shop before signing up
* Checkout that snapshots prices into an order
* Percentage coupons with validity windows
* Redirect-and-return payment flow behind a swappable gateway interface
* Custom user model authenticating by email instead of username
* A "My Account" section per customer: order history, wishlist, saved
  addresses, saved payment methods, their own reviews, personal details and
  password
* An admin panel at `/admin/` for products, orders, coupons and customers,
  linked from the navbar for admins only

## Technologies

* Python 3.11+ (tested on 3.13)
* Django 5.2 LTS
* Pillow and sorl-thumbnail for product images
* django-environ for configuration
* pytest-django for the test suite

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
development — every setting has a development default.

## Demo data

A fresh database has no products. To get a shop you can click through:

```shell
python manage.py seed_demo
```

That creates six products across four sub-categories, a coupon, and two
accounts:

| Account | Email | Password |
| --- | --- | --- |
| Admin | `admin@example.com` | `demo-pass-4321` |
| Customer | `customer@example.com` | `demo-pass-4321` |

Log in as the admin and an **Admin** link appears in the navbar, leading to the
admin panel at http://127.0.0.1:8000/admin/. Customers never see the link, and
the admin login refuses their accounts.

Coupon `WELCOME10` takes 10% off. The demo customer's account comes filled in:
a home address, a Visa card and a bKash wallet, two wishlist items and a review.
The command is idempotent, so running it again is harmless.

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
| My orders | Every order placed, paid or awaiting payment, with its items |
| Wishlist | Products saved with the heart button on a product page |
| Addresses | Saved delivery addresses, one marked as default |
| Payment methods | Saved cards and bKash / Nagad / Rocket wallets, one default |
| My reviews | Every review the customer wrote, editable and deletable |
| Personal details | Name, email, phone, and a password change page |

A saved payment method stores **only the last four digits**, the card brand and
the expiry: enough for a customer to recognise it, never enough to charge it.
There is no field for a full card number or CVV, and the form refuses one. The
real card details are always typed on the payment provider's own page, which
keeps the shop out of PCI DSS scope.

Every address, payment method, wishlist entry and review is looked up through
the logged-in user, so another customer's id returns a 404. The design is in
`docs/superpowers/specs/2026-12-04-account-section-design.md`.

## Running the tests

```shell
pip install -r requirements-dev.txt
pytest
```

## Configuration

Settings are read from the environment, falling back to development defaults.
Copy `.env.example` to `.env` to override any of them:

| Variable | Default | Notes |
| --- | --- | --- |
| `SECRET_KEY` | insecure dev key | Required in production. |
| `DEBUG` | `True` | Turning this off also enables HSTS, SSL redirect and secure cookies. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma separated. |
| `DATABASE_URL` | local SQLite file | e.g. `postgres://user:pass@host:5432/db`. |
| `PAYMENT_GATEWAY` | `orders.gateways.FakeGateway` | Dotted path to the gateway class. |
| `SSLCOMMERZ_STORE_ID` / `SSLCOMMERZ_STORE_PASSWORD` | empty | Only for `SslcommerzGateway`. |
| `SSLCOMMERZ_SANDBOX` | `True` | `False` sends payments to the live gateway. |

For PostgreSQL, uncomment the driver in `requirements.txt` and set
`DATABASE_URL`.

Before deploying, confirm the configuration with:

```shell
python manage.py check --deploy
```

## Payments

`orders/gateways.py` defines the whole contract between the shop and a payment
provider:

```python
start(order, callback_url) -> str            # where to send the customer
verify(request) -> PaymentResult             # did the provider confirm it?
```

`verify` deliberately does not touch the order. The view applies the state
change inside a transaction, which keeps a replayed callback idempotent and puts
the ownership check in one place.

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
The tests in `orders/test_sslcommerz.py` fake the API, so they need no
credentials.

Two rules the gateway layer relies on, worth preserving in any implementation:

* The amount charged is always computed from the order on the server. It is
  never read from the URL, the form, or the session.
* Every order lookup is scoped to `request.user`.

## Project layout

```
accounts/   custom email-based user, login, and the My Account section
            (addresses, payment methods, wishlist; account_views.py)
shop/       categories, products, reviews, seed_demo command
cart/       session cart (cart/utils/cart.py) and its views
orders/     orders, coupons, payments and gateway adapters
templates/  base layout, navbar, error pages
docs/       design documents
```

## Credits

* [mongard](https://www.mongard.ir/courses/django-online-shop/)

## Contributors

* [MrRezoo](https://github.com/MrRezoo)

## License

Distributed under the MIT License. See [license](LICENSE) for more information.
