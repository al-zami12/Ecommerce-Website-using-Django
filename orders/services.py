"""What happens to an order when it is paid, and its stock bookkeeping.

`confirm_payment` is the one place an order becomes paid, whichever channel
reported the payment: the customer's browser coming back to `verify`, or the
gateway calling the shop directly (IPN). Callers only have to say which
Payment was verified; everything else, including replays, is handled here.

Stock is taken when an order is placed, not when it is paid: otherwise two
customers could both pay for the last unit. An order that never gets paid is
cancelled after settings.UNPAID_ORDER_HOURS (or by the customer), which puts its
units back. A customer can have only MAX_UNPAID_ORDERS at a time, so nobody can
take a product off sale without paying.
"""

import logging
from datetime import timedelta
from enum import Enum

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Exists, F, OuterRef
from django.utils import timezone

from orders.emails import send_order_paid
from orders.models import Order, Payment
from shop.models import Product

logger = logging.getLogger(__name__)


MAX_UNPAID_ORDERS = 3
# An order whose payment was just started gets this much longer, and no more:
# the customer may be on the gateway's page.
PAYMENT_GRACE = timedelta(hours=1)


class TooManyUnpaidOrders(Exception):
    """The customer already has MAX_UNPAID_ORDERS waiting for payment."""


def check_unpaid_orders(user):
    """Raise TooManyUnpaidOrders if `user` may not place another yet. Run inside transaction.atomic().

    Locking the customer's row makes two checkouts sent at once take turns, so
    they cannot both see room for one more.
    """
    get_user_model().objects.select_for_update().get(pk=user.pk)
    if user.orders.filter(status=Order.Status.PENDING).count() >= MAX_UNPAID_ORDERS:
        raise TooManyUnpaidOrders


def expire_unpaid_orders(older_than=None, product=None):
    """Cancel orders left unpaid for longer than `older_than` and put their stock back. Returns how many.

    Run on a schedule by `manage.py expire_orders`, and also whenever a shopper
    meets a shortage (then only for that `product`), so stock comes back even
    where nobody set up the schedule.
    """
    now = timezone.now()
    cutoff = now - (older_than or timedelta(hours=settings.UNPAID_ORDER_HOURS))
    being_paid = Payment.objects.filter(order=OuterRef('pk'), created__gte=now - PAYMENT_GRACE)
    stale = (Order.objects.filter(status=Order.Status.PENDING, created__lt=cutoff)
             # Only for a while: starting a payment every hour must not hold stock forever.
             .exclude(Exists(being_paid), created__gte=cutoff - PAYMENT_GRACE))
    if product is not None:
        stale = stale.filter(items__product=product).distinct()

    cancelled = 0
    for pk in list(stale.values_list('pk', flat=True)):
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=pk)
            if not order.is_pending:   # paid or cancelled since the query ran
                continue
            order.status = Order.Status.CANCELLED
            order.save(update_fields=['status', 'updated'])
            release_stock(order)
            cancelled += 1
    if cancelled:
        logger.info('Cancelled %s unpaid order(s) and released their stock.', cancelled)
    return cancelled


class OutOfStock(Exception):
    """A line asked for more units than are left. `product` is the one that ran out."""

    def __init__(self, product):
        super().__init__(f'Not enough {product.name} in stock.')
        self.product = product


def reserve_stock(order):
    """Take every line's quantity off its product. Run inside transaction.atomic().

    Each decrement is a single conditional UPDATE (stock >= quantity), so two
    checkouts racing for the last unit cannot both succeed: the second updates
    no row and raises OutOfStock, rolling its whole order back. Products are
    always taken in the same order, here and in release_stock, so two orders for
    the same products never wait for each other.
    """
    for item in order.items.select_related('product').order_by('product_id'):
        taken = Product.objects.filter(pk=item.product_id, stock__gte=item.quantity).update(
            stock=F('stock') - item.quantity)
        if not taken:
            raise OutOfStock(item.product)


def release_stock(order):
    """Put a cancelled order's units back on the shelf."""
    for item in order.items.order_by('product_id'):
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
