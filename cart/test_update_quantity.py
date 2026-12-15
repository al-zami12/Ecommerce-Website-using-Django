"""The cart page lets a customer set a quantity, not only add more."""

import pytest
from django.urls import reverse

from cart.utils.cart import CART_SESSION_ID


@pytest.fixture
def cart_with_five(client, product):
    client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': 5})
    return client


def quantity(client, product):
    return client.session[CART_SESSION_ID][str(product.id)]['quantity']


@pytest.mark.django_db
class TestUpdateQuantity:
    def test_sets_the_quantity_outright(self, cart_with_five, product):
        cart_with_five.post(reverse('cart:cart_update', args=[product.id]), {'quantity': 2})

        assert quantity(cart_with_five, product) == 2

    def test_rejects_out_of_range_quantities(self, cart_with_five, product):
        cart_with_five.post(reverse('cart:cart_update', args=[product.id]), {'quantity': 0})
        cart_with_five.post(reverse('cart:cart_update', args=[product.id]), {'quantity': 50})

        assert quantity(cart_with_five, product) == 5

    def test_requires_post(self, cart_with_five, product):
        assert cart_with_five.get(reverse('cart:cart_update', args=[product.id])).status_code == 405

    def test_cart_page_shows_the_form(self, cart_with_five, product):
        page = cart_with_five.get(reverse('cart:detail')).content.decode()

        assert reverse('cart:cart_update', args=[product.id]) in page
