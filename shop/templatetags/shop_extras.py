"""Template helpers shared by every app's templates."""

from decimal import Decimal, InvalidOperation

from django import template
from django.conf import settings

register = template.Library()


@register.filter
def money(value):
    """Format an amount in the shop's currency: 1299.5 -> "৳1,299.50".

    The symbol comes from settings.CURRENCY_SYMBOL, the same setting the
    payment gateway charges in (CURRENCY_CODE), so what a customer reads is
    what they are charged.
    """
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return value
    sign = '-' if amount < 0 else ''
    return f'{sign}{settings.CURRENCY_SYMBOL}{abs(amount):,.2f}'
