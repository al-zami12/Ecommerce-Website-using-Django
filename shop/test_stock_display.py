"""Stock is shown truthfully: in stock, only N left, or out of stock."""

import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestStockDisplay:
    def test_plenty_in_stock(self, client, make_product):
        product = make_product('plenty', stock=40)

        page = client.get(product.get_absolute_url()).content.decode()

        assert 'In stock' in page

    def test_low_stock_shows_the_count(self, client, make_product):
        product = make_product('nearly-gone', stock=3)

        page = client.get(product.get_absolute_url()).content.decode()

        assert 'Only 3 left' in page

    def test_out_of_stock_hides_add_to_cart(self, client, make_product):
        product = make_product('sold-out', stock=0)

        page = client.get(product.get_absolute_url()).content.decode()

        assert 'Out of stock' in page
        assert reverse('cart:cart_add', args=[product.id]) not in page

    def test_listing_marks_sold_out_products(self, client, make_product):
        make_product('sold-out', stock=0)

        page = client.get(reverse('shop:home')).content.decode()

        assert 'Out of stock' in page
