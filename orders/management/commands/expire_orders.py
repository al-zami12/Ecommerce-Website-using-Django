"""Cancel orders that were placed but never paid, and put their stock back.

Placing an order reserves its stock, so an abandoned order would hold units
forever. Run this regularly (cron, a scheduled task, or by hand):

    python manage.py expire_orders            # older than UNPAID_ORDER_HOURS
    python manage.py expire_orders --hours 6

The rules, and why an order being paid right now is left alone for a while, are
in orders.services.expire_unpaid_orders.
"""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand

from orders.services import expire_unpaid_orders


class Command(BaseCommand):
    help = 'Cancel unpaid orders older than --hours and release their stock.'

    def add_arguments(self, parser):
        parser.add_argument('--hours', type=int, default=settings.UNPAID_ORDER_HOURS,
                            help='Age after which an unpaid order expires (default: UNPAID_ORDER_HOURS).')

    def handle(self, *args, hours, **options):
        cancelled = expire_unpaid_orders(timedelta(hours=hours))
        self.stdout.write(self.style.SUCCESS(f'Cancelled {cancelled} unpaid order(s) older than {hours} hours.'))
