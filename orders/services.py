"""Stock bookkeeping for orders.

Stock is taken when an order is placed, not when it is paid: otherwise two
customers could both pay for the last unit. An order that never gets paid is
cancelled (by the customer, or by `manage.py expire_orders`), which puts its
units back.
"""

from django.db.models import F

from shop.models import Product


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
