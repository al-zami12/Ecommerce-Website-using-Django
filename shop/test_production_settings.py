"""With DEBUG off, the shop refuses to start until it is configured safely."""

import os
import subprocess
import sys

import pytest
from django.conf import settings

from django_online_shop.production import configuration_problems

GOOD_KEY = 'k3J9-only-for-this-test-8fQ2xLw7Zr5Vb1Nc6Md4'
SAFE = {
    'secret_key': GOOD_KEY,
    'allowed_hosts': ['shop.example.com'],
    'payment_gateway': 'orders.gateways.SslcommerzGateway',
    'store_id': 'shop', 'store_password': 'secret', 'sandbox': False,
    'allow_test_payments': False, 'email_chosen': True,
}


def problems(**changes):
    return ' '.join(configuration_problems(**{**SAFE, **changes}))


class TestConfigurationProblems:
    def test_a_complete_configuration_has_none(self):
        assert configuration_problems(**SAFE) == []

    @pytest.mark.parametrize('key', [
        'django-insecure-dev-only-key-do-not-use-in-production',   # the default, in the public repository
        'replace-me',                                              # .env.example
        'too-short',
        '',
    ])
    def test_a_public_or_weak_secret_key(self, key):
        assert 'SECRET_KEY' in problems(secret_key=key)

    def test_allowing_every_host(self):
        """A made-up Host header would end up in password reset links."""
        assert 'ALLOWED_HOSTS' in problems(allowed_hosts=['*'])

    def test_the_pretend_payment_page(self):
        assert 'PAYMENT_GATEWAY' in problems(payment_gateway='orders.gateways.FakeGateway')

    def test_the_sslcommerz_sandbox(self):
        """Its published test cards would mark real orders paid."""
        assert 'SSLCOMMERZ_SANDBOX' in problems(sandbox=True)

    def test_missing_sslcommerz_credentials(self):
        assert 'SSLCOMMERZ_STORE_ID' in problems(store_id='', store_password='')

    def test_emails_that_only_go_to_the_log(self):
        """Nobody could confirm an address, and reset links would sit in the log."""
        assert 'EMAIL_URL' in problems(email_chosen=False)

    @pytest.mark.parametrize('change', [{'payment_gateway': 'orders.gateways.FakeGateway'}, {'sandbox': True}])
    def test_test_payments_can_be_allowed_on_purpose(self, change):
        assert problems(allow_test_payments=True, **change) == ''


def load(module, **variables):
    """Import `module` in a fresh process, the way a server would, with only these variables set."""
    keep = {name: os.environ[name] for name in ('PATH', 'SYSTEMROOT', 'TEMP', 'HOME') if name in os.environ}
    return subprocess.run([sys.executable, '-c', f'import {module}'], cwd=settings.BASE_DIR, text=True,
                          capture_output=True, env={**keep, **variables})


class TestStartingUp:
    def test_settings_list_every_problem_at_once(self):
        result = load('django_online_shop.settings', DEBUG='False', SECRET_KEY='replace-me',
                      PAYMENT_GATEWAY='orders.gateways.FakeGateway', ALLOW_TEST_PAYMENTS='False')

        assert result.returncode != 0
        assert 'SECRET_KEY' in result.stderr and 'PAYMENT_GATEWAY' in result.stderr

    def test_a_real_server_refuses_debug_mode(self):
        result = load('django_online_shop.wsgi', DEBUG='True')

        assert result.returncode != 0
        assert 'DEBUG' in result.stderr

    def test_a_safe_configuration_starts(self):
        result = load('django_online_shop.wsgi', DEBUG='False', SECRET_KEY=GOOD_KEY, ALLOWED_HOSTS='shop.example.com',
                      PAYMENT_GATEWAY='orders.gateways.SslcommerzGateway', SSLCOMMERZ_STORE_ID='shop',
                      SSLCOMMERZ_STORE_PASSWORD='secret', SSLCOMMERZ_SANDBOX='False',
                      EMAIL_URL='smtp+tls://shop:secret@smtp.example.com:587')

        assert result.returncode == 0, result.stderr
