"""Checks passwords, at a limited rate.

The limit sits here rather than in the login view because Django sends every
password check through this one place: the shop's login, the admin's login, and
any login page added later.
"""

import logging

from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import PermissionDenied

from accounts import throttle
from accounts.client_ip import client_ip

logger = logging.getLogger(__name__)


class ThrottledBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        email = username or kwargs.get('email')
        if request is None or not email:   # not a visitor: a shell or a test
            return super().authenticate(request, username=username, password=password, **kwargs)

        # %r below, because the admin's form accepts any text as an email: a
        # line break in it must not start a new, made-up line in the log.
        if not throttle.start_attempt(request, email):
            logger.warning('Login locked for %r from %s.', email, client_ip(request))
            raise PermissionDenied
        user = super().authenticate(request, username=username, password=password, **kwargs)
        if user is None:
            logger.info('Failed login for %r from %s.', email, client_ip(request))
        else:
            throttle.succeeded(request, email)
        return user
