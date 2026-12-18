"""What happens to an order when it is paid, and its stock bookkeeping.

`confirm_payment` is the one place an order becomes paid, whichever channel
reported the payment: the customer's browser coming back to `verify`, or the
gateway calling the shop directly (IPN). Callers only have to say which
Payment was verified; everything else, including replays, is handled here.

Stock is taken when an order is placed, not when it is paid: otherwise two
customers could both pay for the last unit. An order that never gets paid is
cancelled (by the customer, or by `manage.py expire_orders`), which puts its
units back.
"""

import logging
from enum import Enum

from django.db import transaction
from django.db.models import F

from orders.emails import send_order_paid
from orders.models import Order, Payment
from shop.models import Product

logger = logging.getLogger(__name__)


class OutOfStock(Exception):
    """A line asked for more units than are left. `product` is the one that ran out."""

    def __init__(self, product):
        super().__init__(f'Not enough {product.name} in stock.')
        self.product = product


def reserve_stock(order):
    """Take every line's quantity off its product. Run inside transaction.atomic().

    Each decrement is a single conditional UPDATE (stock >= quantity), so two
    checkouts racing for the last unit cannot both succeed: the second updates
    no row and raises OutOfStock, rolling its whole order back.
    """
    for item in order.items.select_related('product'):
        taken = Product.objects.filter(pk=item.product_id, stock__gte=item.quantity).update(
            stock=F('stock') - item.quantity)
        if not taken:
            raise OutOfStock(item.product)


def release_stock(order):
    """Put a cancelled order's units back on the shelf."""
    for item in order.items.all():
        Product.objects.filter(pk=item.product_id).update(stock=F('stock') + item.quantity)


class Outcome(Enum):
    PAID = 'paid'
    ALREADY_PAID = 'already paid'
    AMOUNT_MISMATCH = 'amount mismatch'


def confirm_payment(payment, reference):
    """Mark `payment`'s order paid, once. Returns (order, Outcome).

    Idempotent: the second report of the same payment finds the order paid
    and changes nothing, so the browser and the IPN can race safely. The
    order row is locked for the whole decision.
    """
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=payment.order_id)

        if order.is_paid:
            return order, Outcome.ALREADY_PAID

        if payment.amount != order.get_total_price:
            payment.status = Payment.Status.FAILED
            payment.save(update_fields=['status', 'updated'])
            logger.warning('Payment %s for order %s authorised %s but the order now totals %s.',
                           payment.token, order.id, payment.amount, order.get_total_price)
            return order, Outcome.AMOUNT_MISMATCH

        if order.status == Order.Status.CANCELLED:
            # Cancelled (by expire_orders, say) while the customer was paying.
            # The money is real, so the order is paid regardless; take its stock
            # back if there is any, and leave a trail for staff if there is not.
            try:
                with transaction.atomic():
                    reserve_stock(order)
            except OutOfStock as shortage:
                logger.warning('Order %s was paid after cancellation but %s is out of stock.',
                               order.id, shortage.product.name)
        order.mark_paid()

        payment.status = Payment.Status.PAID
        payment.reference = reference
        payment.save(update_fields=['status', 'reference', 'updated'])
        transaction.on_commit(lambda: send_order_paid(order))

    logger.info('Order %s paid: payment %s, reference %s.', order.id, payment.token, reference)
    return order, Outcome.PAID


def confirm_free_order(order):
    """Confirm an order whose total is zero, which no gateway can charge."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.is_pending:
            order.mark_paid()
            logger.info('Order %s confirmed with nothing to pay.', order.id)
            transaction.on_commit(lambda: send_order_paid(order))
    return order
