"""Customers may cancel an order while it awaits payment, and only their own."""

import pytest
from django.urls import reverse

from orders.models import Order, OrderItem


@pytest.fixture
def pending(db, user, product):
    order = Order.objects.create(user=user)
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=1)
    return order


def cancel(client, order):
    return client.post(reverse('orders:cancel', args=[order.id]))


@pytest.mark.django_db
class TestCancel:
    def test_owner_can_cancel_an_unpaid_order(self, client, user, pending):
        client.force_login(user)

        cancel(client, pending)

        assert Order.objects.get(pk=pending.pk).status == Order.Status.CANCELLED

    def test_a_paid_order_cannot_be_cancelled(self, client, user, pending):
        pending.mark_paid()
        client.force_login(user)

        cancel(client, pending)

        assert Order.objects.get(pk=pending.pk).status == Order.Status.PAID

    def test_another_customer_gets_404(self, client, other_user, pending):
        client.force_login(other_user)

        assert cancel(client, pending).status_code == 404
        assert Order.objects.get(pk=pending.pk).is_pending

    def test_requires_post(self, client, user, pending):
        client.force_login(user)

        assert client.get(reverse('orders:cancel', args=[pending.id])).status_code == 405
