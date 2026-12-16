"""Category pages: a top-level category shows its sub-categories' products."""

import pytest
from django.urls import reverse

from shop.models import Category


@pytest.fixture
def phones(db):
    parent = Category.objects.create(name='Electronics', slug='electronics')
    return Category.objects.create(name='Phones', slug='phones', is_sub=True, sub_category=parent)


@pytest.mark.django_db
class TestCategoryPages:
    def test_parent_category_lists_its_children_products(self, client, phones, make_product):
        phone = make_product('phone-x')
        phone.category.set([phones])

        response = client.get(reverse('shop:category_filter', args=['electronics']))

        assert list(response.context['products']) == [phone]

    def test_a_product_in_two_children_is_listed_once(self, client, phones, make_product):
        tablets = Category.objects.create(name='Tablets', slug='tablets', is_sub=True,
                                          sub_category=phones.sub_category)
        both = make_product('phablet')
        both.category.set([phones, tablets])

        response = client.get(reverse('shop:category_filter', args=['electronics']))

        assert len(response.context['products']) == 1

    def test_page_names_the_category_it_shows(self, client, phones):
        page = client.get(reverse('shop:category_filter', args=['phones'])).content.decode()

        assert '<h2 class="mb-0">Phones</h2>' in page
        assert 'Show all products' in page
        assert 'No products here yet.' in page


@pytest.mark.django_db
class TestProductDetails:
    def test_makes_no_blanket_shipping_or_stock_promises(self, client, product):
        page = client.get(product.get_absolute_url()).content.decode()

        assert 'Free shipping' not in page
        assert 'Available in stock' not in page

    def test_links_the_products_category(self, client, product, category):
        page = client.get(product.get_absolute_url()).content.decode()

        assert category.get_absolute_url() in page
