"""Regression tests for the shop app.

Each test here corresponds to a defect found in the 2026-08-08 audit; see
docs/superpowers/specs/2026-08-08-shop-hardening-design.md.
"""

from decimal import Decimal

import pytest
from django.db import IntegrityError
from django.urls import reverse

from shop.models import Product, Review


@pytest.mark.django_db
class TestProductPage:
    def test_renders_for_anonymous_visitor(self, client, product):
        """The page used to raise NoReverseMatch on {% url 'login' %}."""
        response = client.get(product.get_absolute_url())

        assert response.status_code == 200
        assert product.name in response.content.decode()

    def test_offers_namespaced_login_link_to_anonymous_visitor(self, client, product):
        response = client.get(product.get_absolute_url())

        assert reverse('accounts:login') in response.content.decode()

    def test_slug_must_be_unique(self, product, make_product):
        with pytest.raises(IntegrityError):
            make_product('test-widget')

    def test_price_keeps_decimal_places(self, product):
        assert Product.objects.get(pk=product.pk).price == Decimal('19.99')


@pytest.mark.django_db
class TestReviews:
    def test_anonymous_review_redirects_to_login_with_next(self, client, product):
        response = client.post(product.get_absolute_url(), {'rating': 5, 'comment': 'Great'})

        assert response.status_code == 302
        assert reverse('accounts:login') in response.url
        assert 'next' in response.url
        assert Review.objects.count() == 0

    def test_authenticated_user_can_review(self, client, user, product):
        client.force_login(user)

        response = client.post(product.get_absolute_url(), {'rating': 5, 'comment': 'Great'})

        assert response.status_code == 302
        assert Review.objects.filter(product=product, user=user).count() == 1

    def test_second_review_by_same_user_is_rejected(self, client, user, product):
        client.force_login(user)
        client.post(product.get_absolute_url(), {'rating': 5, 'comment': 'First'})

        client.post(product.get_absolute_url(), {'rating': 1, 'comment': 'Second'})

        assert Review.objects.filter(product=product, user=user).count() == 1
        assert Review.objects.get(product=product, user=user).comment == 'First'

    def test_average_rating_rounds_to_one_place(self, product, user, other_user):
        Review.objects.create(product=product, user=user, rating=5, comment='a')
        Review.objects.create(product=product, user=other_user, rating=4, comment='b')

        assert Product.objects.get(pk=product.pk).average_rating() == 4.5

    def test_average_rating_is_zero_without_reviews(self, product):
        assert product.average_rating() == 0

    def test_review_shows_the_name_not_the_email(self, client, user, product):
        """User.__str__ is the email address; rendering {{ review.user }} published it."""
        Review.objects.create(product=product, user=user, rating=4, comment='Solid')

        page = client.get(product.get_absolute_url()).content.decode()

        assert user.full_name in page
        assert user.email not in page


@pytest.mark.django_db
class TestHomePage:
    def test_lists_only_available_products(self, client, make_product):
        make_product('visible')
        make_product('hidden', status=False)

        content = client.get(reverse('shop:home')).content.decode()

        assert 'Visible' in content
        assert 'Hidden' not in content

    def test_filters_by_category(self, client, category, make_product):
        in_category = make_product('in-category')
        in_category.category.set([category])
        make_product('out-of-category')

        content = client.get(reverse('shop:category_filter', args=[category.slug])).content.decode()

        assert 'In Category' in content
        assert 'Out Of Category' not in content

    def test_ratings_for_the_whole_listing_take_one_query(
        self, make_product, user, django_assert_num_queries,
    ):
        """average_rating() used to fire a separate aggregate per product.

        Measured on the queryset rather than the rendered page, because
        sorl-thumbnail also queries per image and would mask the difference.
        """
        for index in range(5):
            product = make_product(f'listed-{index}')
            Review.objects.create(product=product, user=user, rating=4, comment='ok')

        with django_assert_num_queries(1):
            products = list(Product.objects.available().with_average_rating())
            ratings = [product.average_rating() for product in products]

        assert ratings == [4.0] * 5

    def test_home_passes_an_annotated_queryset_to_the_template(self, client, make_product):
        make_product('annotated')

        response = client.get(reverse('shop:home'))

        assert all(hasattr(product, 'avg_rating') for product in response.context['products'])
