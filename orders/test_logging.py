"""Payment events leave a trail in the log, which staff can read later."""

import logging

import pytest

from orders.models import Order, OrderItem, Payment
from orders.services import confirm_payment


@pytest.mark.django_db
def test_a_confirmed_payment_is_logged(user, product, caplog):
    order = Order.objects.create(user=user)
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=1)
    attempt = Payment.objects.create(order=order, amount=order.get_total_price, token='tok-9')

    with caplog.at_level(logging.INFO, logger='orders'):
        confirm_payment(attempt, 'BANK-9')

    assert f'Order {order.id} paid: payment tok-9, reference BANK-9.' in caplog.messages


def test_orders_logger_is_configured(settings):
    assert settings.LOGGING['loggers']['orders']['handlers'] == ['console']
