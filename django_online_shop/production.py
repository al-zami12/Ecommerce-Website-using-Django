"""Refuse to run a public shop on development settings.

Every setting has a development default so a fresh clone just works. Those
defaults are dangerous on the internet: the secret key is in the public
repository, and the pretend payment page marks orders paid for free. A warning
is easy to miss, so with DEBUG off settings.py raises these as an error, and
nothing (gunicorn, migrate, a scheduled command) starts until they are fixed.
"""

import sys

from django.core.exceptions import ImproperlyConfigured

FAKE_GATEWAY = 'orders.gateways.FakeGateway'
SSLCOMMERZ_GATEWAY = 'orders.gateways.SslcommerzGateway'
MIN_KEY_LENGTH = 32


def configuration_problems(*, secret_key, allowed_hosts, payment_gateway, store_id, store_password, sandbox,
                           allow_test_payments, email_chosen):
    """What is unsafe about these settings for a public site, one sentence each."""
    problems = []
    if len(secret_key) < MIN_KEY_LENGTH or secret_key.startswith('django-insecure'):
        problems.append(
            'SECRET_KEY is missing, public or too short. Anyone who knows it can forge logins and password reset '
            'links. Make one with: python -c "import secrets; print(secrets.token_urlsafe(50))"')
    if '*' in allowed_hosts:
        problems.append(
            'ALLOWED_HOSTS is "*", which lets a forged request put another site\'s address in password reset '
            'emails. List your own domain names instead.')
    if not allow_test_payments:
        if payment_gateway == FAKE_GATEWAY:
            problems.append(
                'PAYMENT_GATEWAY is the pretend payment page, which marks orders paid for free. '
                f'Set it to {SSLCOMMERZ_GATEWAY}, or set ALLOW_TEST_PAYMENTS=True on a site that sells nothing.')
        if payment_gateway == SSLCOMMERZ_GATEWAY and sandbox:
            problems.append(
                'SSLCOMMERZ_SANDBOX is on, so published test cards pay for real orders. '
                'Set it to False, or set ALLOW_TEST_PAYMENTS=True on a site that sells nothing.')
    if payment_gateway == SSLCOMMERZ_GATEWAY and not (store_id and store_password):
        problems.append('SSLCOMMERZ_STORE_ID and SSLCOMMERZ_STORE_PASSWORD are needed to take payments.')
    if not email_chosen:
        problems.append(
            'EMAIL_URL is not set, so emails would only be printed in the log: customers could not confirm their '
            'address, and anyone reading the log could use their password reset links. '
            'Set it to your mail server, or to consolemail:// if printing them is what you want.')
    return problems


def refuse_if_unsafe(**settings):
    problems = configuration_problems(**settings)
    if problems:
        raise ImproperlyConfigured('The shop will not start with DEBUG off until this is fixed:\n'
                                   + '\n'.join(f'  - {problem}' for problem in problems))


def refuse_debug_on_a_real_server(debug):
    """Called by wsgi.py and asgi.py, which only `manage.py runserver` may load with DEBUG on.

    DEBUG defaults to on, so forgetting it on a server would show visitors the
    source code and settings on every error page.
    """
    if debug and 'runserver' not in sys.argv[1:2]:
        raise ImproperlyConfigured(
            'DEBUG is on, which shows visitors the source code and settings whenever something fails. '
            'Set DEBUG=False on a server, or use "python manage.py runserver" on your own machine.')
