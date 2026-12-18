"""Searching the catalogue by name or description."""

import pytest
from django.urls import reverse


def search(client, q, url=None):
    return client.get(url or reverse('shop:home'), {'q': q})


@pytest.mark.django_db
class TestSearch:
    def test_matches_names_and_descriptions(self, client, make_product):
        kettle = make_product('copper-kettle', description='Whistles on the stove.')
        stove = make_product('camp-stove')
        make_product('oak-chair')

        assert set(search(client, 'kettle').context['products']) == {kettle}
        assert set(search(client, 'STOVE').context['products']) == {kettle, stove}

    def test_hidden_products_are_not_found(self, client, make_product):
        make_product('hidden-kettle', status=False)

        assert list(search(client, 'kettle').context['products']) == []

    def test_works_within_a_category(self, client, product, category, make_product):
        make_product('test-gadget')   # matches "test" but is in no category

        response = search(client, 'test', reverse('shop:category_filter', args=[category.slug]))

        assert list(response.context['products']) == [product]

    def test_says_what_it_searched_for(self, client, product):
        page = search(client, 'nothing-like-this').content.decode()

        assert 'Nothing matches &ldquo;nothing-like-this&rdquo;' in page

    def test_navbar_has_a_search_box(self, client):
        assert 'name="q"' in client.get(reverse('shop:home')).content.decode()
