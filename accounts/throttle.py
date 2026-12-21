"""Slow down password guessing on the login form.

After MAX_FAILURES wrong passwords for one email from one IP address, or
MAX_IP_FAILURES from one IP address across any emails, that pair (or address)
must wait LOCKOUT_SECONDS before trying again. A correct password resets the
email's count. Counts live in Django's cache: with several server processes,
point CACHES at a shared cache (Redis, Memcached or the database) so they agree.
"""

from django.core.cache import cache

MAX_FAILURES = 5
MAX_IP_FAILURES = 20
LOCKOUT_SECONDS = 15 * 60


def _ip(request):
    return request.META.get('REMOTE_ADDR', 'unknown')


def _keys(request, email):
    ip = _ip(request)
    return f'login-fail:{email.strip().lower()}:{ip}', f'login-fail-ip:{ip}'


def is_locked(request, email):
    pair, ip = _keys(request, email)
    return cache.get(pair, 0) >= MAX_FAILURES or cache.get(ip, 0) >= MAX_IP_FAILURES


def record_failure(request, email):
    for key in _keys(request, email):
        cache.add(key, 0, LOCKOUT_SECONDS)
        try:
            cache.incr(key)
        except ValueError:   # expired between add and incr
            cache.set(key, 1, LOCKOUT_SECONDS)


def reset(request, email):
    cache.delete(_keys(request, email)[0])
