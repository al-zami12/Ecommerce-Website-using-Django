"""confirm_payment is the single place an order becomes paid."""

import pytest

from orders.models import Order, OrderItem, Payment
from orders.services import Outcome, confirm_payment


@pytest.fixture
def attempt(db, user, product):
    order = Order.objects.create(user=user)
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=1)
    return Payment.objects.create(order=order, amount=order.get_total_price, token='tok-1')


@pytest.mark.django_db
class TestConfirmPayment:
    def test_marks_the_order_and_the_payment_paid(self, attempt):
        order, outcome = confirm_payment(attempt, 'BANK-1')

        attempt.refresh_from_db()
        assert outcome == Outcome.PAID and order.is_paid
        assert (attempt.status, attempt.reference) == (Payment.Status.PAID, 'BANK-1')

    def test_a_second_report_changes_nothing(self, attempt):
        confirm_payment(attempt, 'BANK-1')

        order, outcome = confirm_payment(attempt, 'BANK-2')

        attempt.refresh_from_db()
        assert outcome == Outcome.ALREADY_PAID
        assert attempt.reference == 'BANK-1'

    def test_amount_mismatch_fails_the_attempt(self, attempt):
        Payment.objects.filter(pk=attempt.pk).update(amount=1)
        attempt.refresh_from_db()

        order, outcome = confirm_payment(attempt, 'BANK-1')

        assert outcome == Outcome.AMOUNT_MISMATCH and not order.is_paid
        assert Payment.objects.get(pk=attempt.pk).status == Payment.Status.FAILED
