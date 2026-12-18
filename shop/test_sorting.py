"""Sorting and pagination on the product list."""

import pytest
from django.urls import reverse

from shop.models import Review


def slugs(response):
    return [p.slug for p in response.context['products']]


@pytest.fixture
def three(make_product):
    return [make_product('bravo', '20.00'), make_product('alpha', '30.00'), make_product('charlie', '10.00')]


@pytest.mark.django_db
class TestSorting:
    def test_defaults_to_name(self, client, three):
        assert slugs(client.get(reverse('shop:home'))) == ['alpha', 'bravo', 'charlie']

    def test_price_both_ways(self, client, three):
        assert slugs(client.get(reverse('shop:home'), {'sort': 'price'})) == ['charlie', 'bravo', 'alpha']
        assert slugs(client.get(reverse('shop:home'), {'sort': '-price'})) == ['alpha', 'bravo', 'charlie']

    def test_best_rated_first_and_unrated_last(self, client, three, user, other_user):
        bravo, alpha, _ = three
        Review.objects.create(product=bravo, user=user, rating=5, comment='x')
        Review.objects.create(product=alpha, user=other_user, rating=2, comment='x')

        assert slugs(client.get(reverse('shop:home'), {'sort': 'rating'})) == ['bravo', 'alpha', 'charlie']

    def test_unknown_sort_falls_back_to_name(self, client, three):
        assert slugs(client.get(reverse('shop:home'), {'sort': 'drop table'}))[0] == 'alpha'


@pytest.mark.django_db
class TestPagination:
    def test_twelve_per_page(self, client, make_product):
        for i in range(14):
            make_product(f'item-{i:02d}')

        first = client.get(reverse('shop:home'))
        second = client.get(reverse('shop:home'), {'page': 2})

        assert len(first.context['products']) == 12
        assert slugs(second) == ['item-12', 'item-13']

    def test_page_links_keep_the_search_and_sort(self, client, make_product):
        for i in range(13):
            make_product(f'lamp-{i:02d}')

        page = client.get(reverse('shop:home'), {'q': 'lamp', 'sort': 'price'}).content.decode()

        assert '?q=lamp&amp;sort=price&amp;page=2' in page

    def test_a_bad_page_number_shows_a_page(self, client, three):
        assert client.get(reverse('shop:home'), {'page': 'x'}).status_code == 200
