"""Sizes and colours: chosen on the product page, kept per cart line, copied onto the order."""

import pytest
from django.urls import reverse

from cart.utils.cart import CART_SESSION_ID, line_key
from orders.models import Order
from orders.testdata import CHECKOUT_ADDRESS
from shop.models import ProductOption


@pytest.fixture
def shirt(make_product):
    shirt = make_product('t-shirt', '500.00')
    for position, size in enumerate(['S', 'M', 'L']):
        ProductOption.objects.create(product=shirt, kind='size', value=size, position=position)
    ProductOption.objects.create(product=shirt, kind='colour', value='Navy')
    return shirt


def add(client, product, **data):
    return client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': 1, **data})


def lines(client):
    return client.get(reverse('cart:detail')).context['lines']


@pytest.mark.django_db
class TestOptions:
    def test_product_page_offers_each_kind(self, client, shirt):
        page = client.get(shirt.get_absolute_url()).content.decode()

        assert 'Choose size' in page and 'Choose colour' in page
        assert page.index('>S<') < page.index('>M<') < page.index('>L<')

    def test_options_are_required(self, client, shirt):
        response = add(client, shirt, size='M')

        assert response.status_code == 302
        assert client.session.get(CART_SESSION_ID, {}) == {}

    def test_an_option_the_product_lacks_is_refused(self, client, shirt):
        add(client, shirt, size='XXL', colour='Navy')

        assert client.session.get(CART_SESSION_ID, {}) == {}

    def test_two_sizes_are_two_lines(self, client, shirt):
        add(client, shirt, size='M', colour='Navy')
        add(client, shirt, size='L', colour='Navy')
        add(client, shirt, size='M', colour='Navy')

        got = {item['options_label']: item['quantity'] for item in lines(client)}
        assert got == {'Colour: Navy, Size: M': 2, 'Colour: Navy, Size: L': 1}

    def test_update_and_remove_touch_only_their_line(self, client, shirt):
        add(client, shirt, size='M', colour='Navy')
        add(client, shirt, size='L', colour='Navy')
        medium = line_key(shirt, {'size': 'M', 'colour': 'Navy'})

        client.post(reverse('cart:cart_update', args=[shirt.id]), {'quantity': 4, 'line': medium})
        assert {i['options']['size']: i['quantity'] for i in lines(client)} == {'M': 4, 'L': 1}

        client.post(reverse('cart:cart_remove', args=[shirt.id]), {'line': medium})
        assert [i['options']['size'] for i in lines(client)] == ['L']

    def test_stock_counts_across_sizes(self, client, shirt):
        shirt.stock = 3
        shirt.save()
        add(client, shirt, size='M', colour='Navy', quantity=2)

        add(client, shirt, size='L', colour='Navy', quantity=5)

        assert {i['options']['size']: i['quantity'] for i in lines(client)} == {'M': 2, 'L': 1}

    def test_a_removed_option_drops_the_line(self, client, shirt):
        add(client, shirt, size='S', colour='Navy')
        ProductOption.objects.filter(product=shirt, value='S').delete()

        assert lines(client) == []

    def test_the_order_records_the_choice(self, client, user, shirt):
        client.force_login(user)
        add(client, shirt, size='M', colour='Navy')

        client.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        item = Order.objects.get(user=user).items.get()
        assert item.options == 'Colour: Navy, Size: M'
        assert item.description == 'T Shirt (Colour: Navy, Size: M)'

    def test_products_without_options_keep_plain_keys(self, client, product):
        add(client, product)

        assert list(client.session[CART_SESSION_ID]) == [str(product.id)]
