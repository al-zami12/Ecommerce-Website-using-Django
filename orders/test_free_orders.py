"""A 100% coupon used to leave an order unpayable: the gateway cannot charge zero."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from orders.models import Coupon, Order, OrderItem, Payment


@pytest.fixture
def free_order(db, user, product):
    now = timezone.now()
    coupon = Coupon.objects.create(code='FREE', discount=100, status=True,
                                   valid_from=now - timedelta(days=1), valid_to=now + timedelta(days=1))
    order = Order.objects.create(user=user, coupon=coupon, discount=coupon.discount)
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=1)
    return order


@pytest.mark.django_db
class TestFreeOrders:
    def test_a_free_order_is_confirmed_without_the_gateway(self, client, user, free_order):
        client.force_login(user)

        response = client.post(reverse('orders:payment', args=[free_order.id]))

        free_order.refresh_from_db()
        assert response.status_code == 302
        assert free_order.is_paid
        assert not Payment.objects.exists()

    def test_the_order_page_offers_to_confirm_it(self, client, user, free_order):
        client.force_login(user)

        page = client.get(reverse('orders:detail', args=[free_order.id])).content.decode()

        assert 'Confirm free order' in page

    def test_another_user_cannot_confirm_it(self, client, other_user, free_order):
        client.force_login(other_user)

        response = client.post(reverse('orders:payment', args=[free_order.id]))

        assert response.status_code == 404
        assert not Order.objects.get(pk=free_order.pk).is_paid
