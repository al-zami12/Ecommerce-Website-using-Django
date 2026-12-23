"""Emails to customers about their own account.

Sent after the change they describe is saved. A mail server that is down is
logged, not raised: the change has already happened either way.
"""

import logging

from django.core.mail import send_mail
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def _send(to, subject, template, **context):
    try:
        send_mail(subject, render_to_string(f'accounts/email/{template}.txt', context), None, [to])
    except Exception:  # noqa: BLE001 - any mail failure is logged, never fatal
        logger.exception('Could not send the %s email.', template)


def send_email_confirmation(to, url):
    # Goes to an address nobody has confirmed yet, so it repeats nothing the
    # sender typed: a name could otherwise carry an advert to a stranger.
    _send(to, 'Confirm your email address for Online Shop', 'confirm', url=url)


def send_email_change_notice(user, new_email, reset_url):
    _send(user.email, 'Your Online Shop email address is being changed', 'change_notice',
          user=user, new_email=new_email, reset_url=reset_url)


def send_password_changed(user, reset_url):
    _send(user.email, 'Your Online Shop password was changed', 'password_changed', user=user, reset_url=reset_url)
