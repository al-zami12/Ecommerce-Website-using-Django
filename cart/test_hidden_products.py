"""A product hidden (status unticked) after it went into a cart must not be sold."""

import pytest
from django.urls import reverse

from cart.utils.cart import CART_SESSION_ID
from orders.models import Order
from orders.testdata import CHECKOUT_ADDRESS


def add(client, product, quantity=1):
    client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': quantity})


def hide(product):
    product.status = False
    product.save()


@pytest.mark.django_db
class TestHiddenProducts:
    def test_cart_drops_a_product_hidden_after_it_was_added(self, client, product):
        add(client, product)
        hide(product)

        response = client.get(reverse('cart:detail'))

        assert 'Your cart is empty' in response.content.decode()
        assert client.session[CART_SESSION_ID] == {}

    def test_checkout_leaves_out_a_hidden_product(self, client, user, product, make_product):
        client.force_login(user)
        still_on_sale = make_product('still-on-sale')
        add(client, product)
        add(client, still_on_sale)
        hide(product)

        client.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        assert list(Order.objects.get().items.values_list('product__slug', flat=True)) == ['still-on-sale']

    def test_checkout_refuses_a_cart_with_only_hidden_products(self, client, user, product):
        client.force_login(user)
        add(client, product)
        hide(product)

        response = client.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        assert response.status_code == 302
        assert response.url == reverse('cart:detail')
        assert not Order.objects.exists()

    def test_hidden_product_page_has_no_add_to_cart(self, client, product):
        hide(product)

        page = client.get(product.get_absolute_url()).content.decode()

        assert 'no longer available' in page
        assert reverse('cart:cart_add', args=[product.id]) not in page
