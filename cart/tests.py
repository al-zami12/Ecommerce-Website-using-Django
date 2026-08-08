"""Regression tests for the session cart."""

from decimal import Decimal

import pytest
from django.urls import reverse

from cart.utils.cart import CART_SESSION_ID, Cart


@pytest.mark.django_db
class TestCartObject:
    def test_new_cart_is_empty_and_falsy(self, session_request):
        cart = Cart(session_request())

        # Without __len__, `{% if cart %}` was always true and the
        # "your cart is empty" branch of the template was unreachable.
        assert len(cart) == 0
        assert not cart
        assert list(cart) == []

    def test_add_accumulates_quantity(self, session_request, product):
        cart = Cart(session_request())

        cart.add(product, quantity=2)
        cart.add(product, quantity=3)

        assert len(cart) == 5

    def test_add_clamps_to_maximum(self, session_request, product):
        """Repeated adds used to walk straight past the form's max of 9."""
        cart = Cart(session_request())

        for _ in range(5):
            cart.add(product, quantity=4)

        assert len(cart) == Cart.MAX_QUANTITY

    def test_add_with_override_replaces_quantity(self, session_request, product):
        cart = Cart(session_request())
        cart.add(product, quantity=5)

        cart.add(product, quantity=2, override=True)

        assert len(cart) == 2

    def test_total_price_uses_decimal(self, session_request, product):
        cart = Cart(session_request())

        cart.add(product, quantity=3)

        assert cart.get_total_price() == Decimal('59.97')

    def test_iteration_exposes_product_and_line_total(self, session_request, product):
        cart = Cart(session_request())
        cart.add(product, quantity=2)

        (item,) = list(cart)

        assert item['product'] == product
        assert item['total_price'] == Decimal('39.98')

    def test_deleted_product_is_pruned_not_yielded(self, session_request, product):
        """A deleted product used to yield a row with no product and no price."""
        request = session_request()
        cart = Cart(request)
        cart.add(product, quantity=1)
        product.delete()

        assert list(cart) == []
        assert request.session[CART_SESSION_ID] == {}

    def test_clear_on_empty_cart_does_not_raise(self, session_request):
        cart = Cart(session_request())

        cart.clear()  # used to raise KeyError

        assert len(cart) == 0

    def test_clear_empties_a_full_cart(self, session_request, product):
        request = session_request()
        cart = Cart(request)
        cart.add(product, quantity=2)

        cart.clear()

        assert len(cart) == 0
        assert CART_SESSION_ID not in request.session

    def test_remove_drops_the_line(self, session_request, product):
        cart = Cart(session_request())
        cart.add(product, quantity=2)

        cart.remove(product)

        assert len(cart) == 0


@pytest.mark.django_db
class TestCartViews:
    def test_add_requires_post(self, client, product):
        response = client.get(reverse('cart:cart_add', args=[product.id]))

        assert response.status_code == 405

    def test_add_puts_the_product_in_the_session(self, client, product):
        response = client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': 2})

        assert response.status_code == 302
        assert client.session[CART_SESSION_ID][str(product.id)]['quantity'] == 2

    def test_add_rejects_out_of_range_quantity(self, client, product):
        response = client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': 99})

        assert response.status_code == 302
        assert client.session.get(CART_SESSION_ID, {}) == {}

    def test_unavailable_product_cannot_be_added(self, client, make_product):
        hidden = make_product('hidden-thing', status=False)

        response = client.post(reverse('cart:cart_add', args=[hidden.id]), {'quantity': 1})

        assert response.status_code == 404

    def test_remove_rejects_get(self, client, product):
        """Removal over GET meant a state change with no CSRF protection."""
        response = client.get(reverse('cart:cart_remove', args=[product.id]))

        assert response.status_code == 405

    def test_remove_accepts_post(self, client, product):
        client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': 1})

        response = client.post(reverse('cart:cart_remove', args=[product.id]))

        assert response.status_code == 302
        assert client.session[CART_SESSION_ID] == {}

    def test_detail_page_renders(self, client, product):
        client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': 1})

        response = client.get(reverse('cart:detail'))

        assert response.status_code == 200
        assert product.name in response.content.decode()
