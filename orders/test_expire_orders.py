"""expire_orders cancels abandoned unpaid orders and releases their stock."""

import io
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from orders.models import Order, OrderItem, Payment
from orders.services import reserve_stock
from shop.models import Product


def placed(user, product, hours_ago, quantity=2):
    order = Order.objects.create(user=user)
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=quantity)
    reserve_stock(order)
    Order.objects.filter(pk=order.pk).update(created=timezone.now() - timedelta(hours=hours_ago))
    return order


def expire(**options):
    call_command('expire_orders', stdout=io.StringIO(), **options)


@pytest.mark.django_db
class TestExpireOrders:
    def test_cancels_old_unpaid_orders_and_restores_stock(self, user, make_product):
        product = make_product('widget', stock=10)
        old = placed(user, product, hours_ago=30)

        expire()

        assert Order.objects.get(pk=old.pk).status == Order.Status.CANCELLED
        assert Product.objects.get(pk=product.pk).stock == 10

    def test_leaves_recent_orders_alone(self, user, make_product):
        product = make_product('widget', stock=10)
        recent = placed(user, product, hours_ago=1)

        expire()

        assert Order.objects.get(pk=recent.pk).is_pending

    def test_hours_option(self, user, make_product):
        order = placed(user, make_product('widget', stock=10), hours_ago=7)

        expire(hours=6)

        assert Order.objects.get(pk=order.pk).status == Order.Status.CANCELLED

    def test_skips_an_order_being_paid_right_now(self, user, make_product):
        order = placed(user, make_product('widget', stock=10), hours_ago=2.5)
        Payment.objects.create(order=order, amount=1, token='in-progress')

        expire()

        assert Order.objects.get(pk=order.pk).is_pending

    def test_never_touches_paid_orders(self, user, make_product):
        order = placed(user, make_product('widget', stock=10), hours_ago=30)
        order.mark_paid()

        expire()

        assert Order.objects.get(pk=order.pk).status == Order.Status.PAID
