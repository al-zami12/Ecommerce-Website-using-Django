"""Limits on how often something may be tried: logins, reset emails, coupon codes.

    GUESSES = Limit('coupon', 10, timedelta(hours=1))
    if not GUESSES.hit(user.pk):
        ...refuse...

Counts live in the database, which every server process already shares, so a
limit holds however many gunicorn workers run and survives a restart. (Django's
in-memory cache is separate in each worker, and its database cache can neither
count safely nor keep a time limit while counting.)
"""

from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import salted_hmac

from accounts.models import AttemptCount


@dataclass(frozen=True)
class Limit:
    """At most `times` attempts in each period of length `per`, starting at the first attempt."""

    name: str
    times: int
    per: timedelta

    def hit(self, *who):
        """Count one attempt by `who`. False once there have been too many.

        Call it before doing the thing being limited: counting afterwards lets
        any number of simultaneous attempts through. The row lock makes those
        simultaneous attempts queue up here.
        """
        now = timezone.now()
        with transaction.atomic():
            row, created = AttemptCount.objects.select_for_update().get_or_create(
                key=self._key(who), defaults={'expires': now + self.per})
            if row.expires <= now:
                row.count, row.expires = 0, now + self.per
            row.count += 1
            row.save()
        if created:
            _delete_expired(now)
        return row.count <= self.times

    def used_up(self, *who):
        """Would the next attempt be refused? Counts nothing."""
        return self._current(who).filter(count__gte=self.times).exists()

    def give_back(self, *who):
        """Take back one counted attempt that turned out to be fine."""
        self._current(who).filter(count__gt=0).update(count=F('count') - 1)

    def forget(self, *who):
        self._current(who).delete()

    def _current(self, who):
        return AttemptCount.objects.filter(key=self._key(who), expires__gt=timezone.now())

    def _key(self, who):
        # Hashed, so the table never holds anyone's email or IP address.
        return salted_hmac('accounts.limits', '\0'.join([self.name, *map(str, who)]), algorithm='sha256').hexdigest()


def _delete_expired(now, batch=100):
    """Keep the table small. Rows another request is using right now are skipped, not waited for."""
    with transaction.atomic():
        old = AttemptCount.objects.select_for_update(skip_locked=True).filter(expires__lte=now)
        AttemptCount.objects.filter(pk__in=list(old.values_list('pk', flat=True)[:batch])).delete()
