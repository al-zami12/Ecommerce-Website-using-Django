"""Customers get an email when their order is paid."""

import pytest
from django.core import mail

from orders.models import Order, OrderItem, Payment
from orders.services import confirm_free_order, confirm_payment


@pytest.fixture
def attempt(db, user, product):
    order = Order.objects.create(user=user, ship_name='Rahim Uddin', ship_line1='House 12', ship_city='Dhaka')
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=2)
    return Payment.objects.create(order=order, amount=order.get_total_price, token='tok-1')


@pytest.mark.django_db
class TestOrderPaidEmail:
    def test_payment_sends_a_receipt(self, attempt, user, product, django_capture_on_commit_callbacks):
        with django_capture_on_commit_callbacks(execute=True):
            confirm_payment(attempt, 'BANK-1')

        assert len(mail.outbox) == 1
        message = mail.outbox[0]
        assert message.to == [user.email]
        assert f'#{attempt.order_id} is confirmed' in message.subject
        assert f'2 x {product.name}' in message.body
        assert 'House 12' in message.body

    def test_a_replay_sends_nothing_more(self, attempt, django_capture_on_commit_callbacks):
        with django_capture_on_commit_callbacks(execute=True):
            confirm_payment(attempt, 'BANK-1')
            confirm_payment(attempt, 'BANK-1')

        assert len(mail.outbox) == 1

    def test_free_orders_get_one_too(self, attempt, django_capture_on_commit_callbacks):
        with django_capture_on_commit_callbacks(execute=True):
            confirm_free_order(attempt.order)

        assert len(mail.outbox) == 1

    def test_a_mail_failure_does_not_undo_the_payment(self, attempt, monkeypatch,
                                                      django_capture_on_commit_callbacks):
        def broken(*args, **kwargs):
            raise OSError('mail server down')
        monkeypatch.setattr('orders.emails.send_mail', broken)

        with django_capture_on_commit_callbacks(execute=True):
            order, _ = confirm_payment(attempt, 'BANK-1')

        assert Order.objects.get(pk=order.pk).is_paid
