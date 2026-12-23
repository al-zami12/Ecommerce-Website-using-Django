"""Links that prove a customer can read mail at an address.

The link carries a signed note: "this account, this address". Nothing is stored
until it is used. The signature also covers the account's current email address
and password, so a change to either cancels every link sent before it.
"""

from datetime import timedelta

from django.core import signing
from django.db import IntegrityError, transaction
from django.utils.crypto import constant_time_compare, salted_hmac

from accounts.models import User

SALT = 'accounts.email-confirmation'
MAX_AGE = timedelta(days=1)


def _fingerprint(user):
    return salted_hmac(SALT, f'{user.email}|{user.password}', algorithm='sha256').hexdigest()[:32]


def make_token(user, email):
    return signing.dumps({'user': user.pk, 'email': email, 'state': _fingerprint(user)}, salt=SALT)


def address_in(token):
    """The address `token` would confirm, or None if the link is no longer good."""
    _, email = _read(token)
    return email


def confirm(token):
    """Give the account the address in `token`. Returns the user, or None if the link is no longer good."""
    try:
        with transaction.atomic():
            user, email = _read(token, lock=True)
            if user is not None:
                user.email = email
                user.email_confirmed = True
                user.save(update_fields=['email', 'email_confirmed'])
            return user
    except IntegrityError:   # another account took the address after the link was sent
        return None


def _read(token, lock=False):
    try:
        note = signing.loads(token, salt=SALT, max_age=MAX_AGE)
    except signing.BadSignature:
        return None, None
    users = User.objects.select_for_update() if lock else User.objects
    user = users.filter(pk=note['user'], is_active=True).first()
    if user is None or not constant_time_compare(note['state'], _fingerprint(user)):
        return None, None
    return user, note['email']
