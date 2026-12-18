"""Cancel orders that were placed but never paid, and put their stock back.

Placing an order reserves its stock, so an abandoned order would hold units
forever. Run this regularly (cron, a scheduled task, or by hand):

    python manage.py expire_orders            # older than 24 hours
    python manage.py expire_orders --hours 6

An order whose payment was started in the last hour is left alone: the
customer may be on the gateway's page right now.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone

from orders.models import Order, Payment
from orders.services import release_stock

GRACE = timedelta(hours=1)


class Command(BaseCommand):
    help = 'Cancel unpaid orders older than --hours and release their stock.'

    def add_arguments(self, parser):
        parser.add_argument('--hours', type=int, default=24, help='Age after which an unpaid order expires.')

    def handle(self, *args, hours, **options):
        now = timezone.now()
        recent_payment = Payment.objects.filter(order=OuterRef('pk'), created__gte=now - GRACE)
        stale = (Order.objects.filter(status=Order.Status.PENDING, created__lt=now - timedelta(hours=hours))
                 .exclude(Exists(recent_payment)).values_list('pk', flat=True))

        cancelled = 0
        for pk in list(stale):
            with transaction.atomic():
                order = Order.objects.select_for_update().get(pk=pk)
                if not order.is_pending:   # paid or cancelled since the query ran
                    continue
                order.status = Order.Status.CANCELLED
                order.save(update_fields=['status', 'updated'])
                release_stock(order)
                cancelled += 1

        self.stdout.write(self.style.SUCCESS(f'Cancelled {cancelled} unpaid order(s) older than {hours} hours.'))
