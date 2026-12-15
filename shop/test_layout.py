"""The shared layout: mobile viewport, page titles, no unused scripts."""

import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestLayout:
    def test_pages_declare_a_mobile_viewport(self, client):
        page = client.get(reverse('shop:home')).content.decode()

        assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in page

    def test_home_page_has_a_title(self, client):
        page = client.get(reverse('shop:home')).content.decode()

        assert '<title>Online Shop</title>' in page

    def test_product_page_is_titled_after_the_product(self, client, product):
        page = client.get(product.get_absolute_url()).content.decode()

        assert f'<title>{product.name} | Online Shop</title>' in page

    def test_jquery_is_not_loaded(self, client):
        page = client.get(reverse('shop:home')).content.decode()

        assert 'jquery' not in page.lower()

    def test_cdn_assets_are_pinned_with_integrity_hashes(self, client):
        page = client.get(reverse('shop:home')).content.decode()

        assert page.count('integrity="sha384-') == 3
