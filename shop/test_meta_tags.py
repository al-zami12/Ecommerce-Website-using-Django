"""Descriptions and Open Graph tags, for search results and link previews."""

import re

import pytest
from django.urls import reverse


def meta(page, attr, name):
    match = re.search(rf'<meta {attr}="{re.escape(name)}" content="([^"]*)"', page)
    return match and match.group(1)


@pytest.mark.django_db
class TestMetaTags:
    def test_home_has_a_description_and_preview(self, client):
        page = client.get(reverse('shop:home')).content.decode()

        assert 'delivered anywhere in Bangladesh' in meta(page, 'name', 'description')
        assert meta(page, 'property', 'og:type') == 'website'
        assert meta(page, 'property', 'og:url') == 'http://testserver/'

    def test_product_preview_uses_its_name_price_and_photo(self, client, make_product):
        product = make_product('blue-mug', '350.00', description='<p>A sturdy & blue mug.</p>' + 'x' * 300)

        page = client.get(product.get_absolute_url()).content.decode()

        assert meta(page, 'property', 'og:type') == 'product'
        assert meta(page, 'property', 'og:title') == 'Blue Mug - ৳350.00'
        assert meta(page, 'property', 'og:image') == 'http://testserver/media/products/blue-mug.png'
        description = meta(page, 'name', 'description')
        assert description.startswith('A sturdy &amp; blue mug.') and len(description) < 170
        assert '<p>' not in description

    def test_category_pages_have_their_own_description(self, client, category):
        page = client.get(category.get_absolute_url()).content.decode()

        assert meta(page, 'name', 'description').startswith(f'Shop {category.name}')
