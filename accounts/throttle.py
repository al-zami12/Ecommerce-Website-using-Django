"""Slow down password guessing, on every login page.

After MAX_FAILURES wrong passwords for one email from one address, or
MAX_IP_FAILURES from one address across any emails, further attempts are refused
until LOCKOUT has passed since the first of them. A correct password clears the
email's count. accounts.backends applies this wherever a password is checked.
"""

from datetime import timedelta

from accounts.client_ip import client_ip
from accounts.limits import Limit

MAX_FAILURES = 5
MAX_IP_FAILURES = 20
LOCKOUT = timedelta(minutes=15)
LOCKED_MESSAGE = 'Too many failed attempts. Please wait 15 minutes, or reset your password.'

PER_EMAIL = Limit('login', MAX_FAILURES, LOCKOUT)
PER_ADDRESS = Limit('login-address', MAX_IP_FAILURES, LOCKOUT)


def _email(email):
    return email.strip().lower()


def start_attempt(request, email):
    """Count a login attempt. False if it must be refused without checking the password."""
    ip = client_ip(request)
    # In this order, so someone locked out of one account who keeps trying does
    # not also use up the count they share with everyone else at their address.
    return PER_EMAIL.hit(_email(email), ip) and PER_ADDRESS.hit(ip)


def succeeded(request, email):
    """The password was right, so this was not a failure after all."""
    ip = client_ip(request)
    PER_EMAIL.forget(_email(email), ip)
    PER_ADDRESS.give_back(ip)


def is_locked(request, email):
    ip = client_ip(request)
    return PER_EMAIL.used_up(_email(email), ip) or PER_ADDRESS.used_up(ip)
