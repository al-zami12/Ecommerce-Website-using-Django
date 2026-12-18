"""Emails to customers about their orders.

Sent with transaction.on_commit by the code that changes the order, so a
rolled-back change never emails anyone. A mail server that is down is logged,
not raised: the payment or the shipment has already happened either way.
"""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def _send(order, template):
    context = {'order': order, 'currency': settings.CURRENCY_SYMBOL}
    subject = render_to_string(f'orders/email/{template}_subject.txt', context).strip()
    body = render_to_string(f'orders/email/{template}.txt', context)
    try:
        send_mail(subject, body, None, [order.user.email])
    except Exception:  # noqa: BLE001 - any mail failure is logged, never fatal
        logger.exception('Could not send the %s email for order %s.', template, order.id)


def send_order_paid(order):
    _send(order, 'paid')


def send_order_shipped(order):
    _send(order, 'shipped')
