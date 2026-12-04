# Design: customer account section

Date: 2026-12-04
Status: approved

## Goal

Give every customer one place, under `/accounts/`, that holds everything that
belongs to them: the orders they placed, their saved payment methods, their
personal details and addresses, their wishlist and the reviews they wrote.

Out of scope for this round: using a saved address or payment method at
checkout (orders have no shipping address yet, and adding one changes the
payment flow), password reset by email, account deletion.

## Pages

All behind `login_required`, sharing one layout with a sidebar.

| URL | Page |
| --- | --- |
| `/accounts/` | Overview: counts, latest orders, default address |
| `/accounts/orders/` | Every order the user placed, newest first, paid or not |
| `/accounts/wishlist/` | Saved products, each with add-to-cart and remove |
| `/accounts/addresses/` | Saved addresses: add, edit, delete, make default |
| `/accounts/payment-methods/` | Saved payment methods: add, edit, delete, make default |
| `/accounts/reviews/` | The user's own reviews: edit, delete |
| `/accounts/profile/` | Name, email, phone |
| `/accounts/password/` | Change password (stays logged in) |

The navbar gets a "My Account" menu for logged-in users, and the product page
gets an add/remove wishlist button.

## Data

New models in `accounts`:

* `Address`: label, recipient name, phone, two address lines, city, postal
  code, country, `is_default`.
* `PaymentMethod`: kind (card, bKash, Nagad, Rocket), card brand, nickname,
  **last four digits only**, card expiry, `is_default`.
* `WishlistItem`: user and product, unique together.

`Address` and `PaymentMethod` share an abstract `DefaultPerUser` base: a user's
first row becomes the default, making another row the default clears the old
one, deleting the default promotes the newest remaining row, and a partial
unique constraint guarantees at most one default per user.

Orders and reviews already have a `user` foreign key, so they only gain pages.

## Rules

* **No card data.** A saved payment method is a label for the customer, not a
  stored credential: the form accepts exactly four digits, never a full card
  number or CVV. The real card details are always typed on the gateway's own
  page. Storing them would put the shop in PCI DSS scope.
* **Ownership.** Every lookup of an address, payment method, wishlist item or
  review is scoped to `request.user`; another user's id is a 404.
* **State changes are POST.** Delete, make-default and wishlist add/remove all
  require POST, so they carry CSRF protection.
* The wishlist button's `next` redirect is validated against the host, like
  login's.

## Demo data

`seed_demo` gives the demo customer an address, a card, a bKash wallet, two
wishlist items and a review, so the account section has something to show.
