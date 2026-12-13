"""Prices are shown in the currency the gateway charges in, not a hard-coded $."""

from decimal import Decimal

import pytest

from shop.templatetags.shop_extras import money


@pytest.fixture(autouse=True)
def taka(settings):
    settings.CURRENCY_SYMBOL = '\u09f3'
    settings.CURRENCY_CODE = 'BDT'


class TestMoneyFilter:
    def test_adds_symbol_separators_and_two_places(self):
        assert money(Decimal('124900.5')) == '\u09f3124,900.50'

    def test_negative_amounts_put_the_sign_first(self):
        assert money(Decimal('-10')) == '-\u09f310.00'

    def test_leaves_non_numbers_alone(self):
        assert money('') == ''

    def test_follows_the_setting(self, settings):
        settings.CURRENCY_SYMBOL = '$'
        assert money(5) == '$5.00'


@pytest.mark.django_db
def test_product_page_shows_the_shop_currency(client, product):
    page = client.get(product.get_absolute_url()).content.decode()

    assert '\u09f319.99' in page
    assert '$19.99' not in page
