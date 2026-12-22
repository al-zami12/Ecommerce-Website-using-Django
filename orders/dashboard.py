"""Figures for the staff sales dashboard."""

from datetime import timedelta
from decimal import Decimal

from django.db.models import F, Sum
from django.utils import timezone

from orders.models import Order, OrderItem
from shop.models import Product

DAYS = 30


def nice_ceiling(value):
    """The next "round" number at or above `value` (1, 2, 2.5 or 5 times a power of ten), for the chart's top."""
    if value <= 0:
        return Decimal(100)
    magnitude = Decimal(10) ** (len(str(int(value))) - 1)
    for step in (1, 2, Decimal('2.5'), 5, 10):
        if value <= step * magnitude:
            return Decimal(step) * magnitude
    return 10 * magnitude


def sales_summary(days=DAYS):
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    paid = (Order.objects.filter(status__in=Order.PAID_STATUSES, paid_at__date__gte=start)
            .prefetch_related('items'))

    by_day = {start + timedelta(days=n): Decimal('0.00') for n in range(days)}
    for order in paid:
        by_day[timezone.localtime(order.paid_at).date()] += order.get_total_price

    revenue = sum(by_day.values(), Decimal('0.00'))
    count = len(paid)
    top = nice_ceiling(max(by_day.values()))
    ticks = [top * n / 4 for n in range(4, -1, -1)]
    # Label the first day, every 7th, and the last, but never two labels close enough to collide.
    labelled = {n for n in range(0, days, 7) if n <= days - 4} | {days - 1}
    bars = [{'day': day, 'revenue': amount, 'height': float(amount / top * 100), 'label': n in labelled}
            for n, (day, amount) in enumerate(by_day.items())]

    best_sellers = (OrderItem.objects
                    .filter(order__status__in=Order.PAID_STATUSES, order__paid_at__date__gte=start)
                    .values('product_id', 'product_name')
                    .annotate(units=Sum('quantity'), takings=Sum(F('price') * F('quantity')))
                    .order_by('-units', 'product_name')[:5])

    return {
        'days': days,
        'start': start,
        'today': today,
        'revenue': revenue,
        'order_count': count,
        'average_order': (revenue / count).quantize(Decimal('0.01')) if count else Decimal('0.00'),
        'to_ship': Order.objects.filter(status=Order.Status.PAID).count(),
        'bars': bars,
        'ticks': ticks,
        'best_sellers': list(best_sellers),
        'low_stock': Product.objects.available().filter(stock__lte=Product.LOW_STOCK).order_by('stock', 'name'),
    }
