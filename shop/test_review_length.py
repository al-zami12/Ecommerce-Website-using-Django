"""A review is a few paragraphs, not a way to fill the page or the database."""

import pytest

from shop.models import Review


@pytest.mark.django_db
class TestReviewLength:
    def post(self, client, product, length):
        return client.post(product.get_absolute_url(), {'rating': 5, 'comment': 'x' * length})

    def test_a_giant_review_is_refused(self, client, user, product):
        client.force_login(user)

        response = self.post(client, product, 2001)

        assert 'at most 2000 characters' in response.content.decode()
        assert not Review.objects.exists()

    def test_a_long_one_is_fine(self, client, user, product):
        client.force_login(user)

        self.post(client, product, 2000)

        assert Review.objects.exists()
