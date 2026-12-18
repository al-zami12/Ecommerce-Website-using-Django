"""Stock is reserved when an order is placed and released when it is cancelled."""

import pytest
from django.urls import reverse

from cart.utils.cart import CART_SESSION_ID
from orders.models import Order
from orders.testdata import CHECKOUT_ADDRESS
from shop.models import Product


def stock(product):
    return Product.objects.get(pk=product.pk).stock


def add(client, product, quantity):
    return client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': quantity})


@pytest.fixture
def shopper(client, user):
    client.force_login(user)
    return client


@pytest.mark.django_db
class TestStock:
    def test_placing_an_order_takes_the_units(self, shopper, make_product):
        product = make_product('widget', stock=5)
        add(shopper, product, 2)

        shopper.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        assert stock(product) == 3

    def test_cancelling_puts_them_back(self, shopper, make_product):
        product = make_product('widget', stock=5)
        add(shopper, product, 2)
        shopper.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        shopper.post(reverse('orders:cancel', args=[Order.objects.get().id]))

        assert stock(product) == 5

    def test_the_cart_holds_no_more_than_is_in_stock(self, shopper, make_product):
        product = make_product('widget', stock=3)

        add(shopper, product, 5)

        assert shopper.session[CART_SESSION_ID][str(product.id)]['quantity'] == 3

    def test_a_sold_out_product_cannot_be_added(self, shopper, make_product):
        product = make_product('widget', stock=0)

        add(shopper, product, 1)

        assert str(product.id) not in shopper.session.get(CART_SESSION_ID, {})

    def test_stock_that_ran_out_since_the_cart_blocks_the_whole_order(self, shopper, make_product):
        plenty, scarce = make_product('plenty', stock=10), make_product('scarce', stock=2)
        add(shopper, plenty, 1)
        add(shopper, scarce, 2)
        Product.objects.filter(pk=scarce.pk).update(stock=1)   # someone else bought one

        response = shopper.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        assert response.url == reverse('cart:detail')
        assert not Order.objects.exists()
        assert (stock(plenty), stock(scarce)) == (10, 1)   # nothing half-reserved
        assert shopper.session[CART_SESSION_ID]            # the cart survives
