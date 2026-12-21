"""Reviews from people who paid for the product carry a "Verified buyer" badge."""

import pytest

from accounts.models import User
from orders.models import Order, OrderItem
from shop.models import Review


def bought(user, product, status):
    order = Order.objects.create(user=user, status=status)
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=1)


def badges(client, product):
    reviews = client.get(product.get_absolute_url()).context['reviews']
    return {review.user.email: review.verified_buyer for review in reviews}


@pytest.mark.django_db
class TestVerifiedBuyer:
    def test_paid_shipped_and_delivered_count(self, client, product, user, other_user):
        third = User.objects.create_user('third@example.com', 'Buyer Three', '0000000009', 'x-Pass-1234')
        bought(user, product, Order.Status.PAID)
        bought(other_user, product, Order.Status.DELIVERED)
        bought(third, product, Order.Status.PENDING)
        for reviewer in (user, other_user, third):
            Review.objects.create(product=product, user=reviewer, rating=4, comment='Good.')

        assert badges(client, product) == {user.email: True, other_user.email: True, third.email: False}

    def test_buying_another_product_does_not_count(self, client, product, make_product, user):
        bought(user, make_product('something-else'), Order.Status.PAID)
        Review.objects.create(product=product, user=user, rating=4, comment='Good.')

        assert badges(client, product) == {user.email: False}

    def test_the_badge_shows(self, client, product, user):
        bought(user, product, Order.Status.PAID)
        Review.objects.create(product=product, user=user, rating=5, comment='Great.')

        assert 'Verified buyer' in client.get(product.get_absolute_url()).content.decode()
