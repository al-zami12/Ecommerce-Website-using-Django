"""Five wrong passwords lock that email out for 15 minutes; a right one resets the count.

The shop's login and the admin's share one count, kept by accounts.backends.
"""

import logging

import pytest
from django.contrib.auth.backends import ModelBackend
from django.urls import reverse

from accounts import throttle
from accounts.models import AttemptCount


def attempt(client, email, password, ip='10.0.0.1'):
    return client.post(reverse('accounts:login'), {'email': email, 'password': password}, REMOTE_ADDR=ip)


def logged_in(client):
    return '_auth_user_id' in client.session


@pytest.mark.django_db
class TestLoginThrottle:
    def test_locks_after_five_failures_even_with_the_right_password(self, client, user, password):
        for _ in range(throttle.MAX_FAILURES):
            attempt(client, user.email, 'wrong-guess')

        response = attempt(client, user.email, password)

        assert not logged_in(client)
        assert 'Too many failed attempts' in response.content.decode()

    def test_fewer_failures_still_let_the_owner_in(self, client, user, password):
        for _ in range(throttle.MAX_FAILURES - 1):
            attempt(client, user.email, 'wrong-guess')

        attempt(client, user.email, password)

        assert logged_in(client)

    def test_a_success_resets_the_count(self, client, user, password):
        for _ in range(throttle.MAX_FAILURES - 1):
            attempt(client, user.email, 'wrong-guess')
        attempt(client, user.email, password)
        client.post(reverse('accounts:logout'))

        attempt(client, user.email, 'wrong-guess')
        attempt(client, user.email, password)

        assert logged_in(client)

    def test_another_ip_is_not_locked_out(self, client, user, password):
        for _ in range(throttle.MAX_FAILURES):
            attempt(client, user.email, 'wrong-guess', ip='10.0.0.1')

        attempt(client, user.email, password, ip='10.0.0.2')

        assert logged_in(client)

    def test_one_ip_guessing_many_emails_is_locked(self, client, user, password):
        for i in range(throttle.MAX_IP_FAILURES):
            attempt(client, f'someone{i}@example.com', 'wrong-guess')

        attempt(client, user.email, password)

        assert not logged_in(client)

    def test_capital_letters_do_not_give_more_guesses(self, client, user, password):
        for email in ('BUYER@example.com', 'Buyer@example.com', 'bUyer@example.com', user.email, user.email):
            attempt(client, email, 'wrong-guess')

        attempt(client, user.email, password)

        assert not logged_in(client)

    def test_successful_logins_do_not_use_up_a_shared_address(self, client, user, password):
        """An office or a mobile network puts many customers behind one address."""
        for _ in range(throttle.MAX_IP_FAILURES + 1):
            attempt(client, user.email, password)
            assert logged_in(client)
            client.post(reverse('accounts:logout'))

    def test_the_attempt_is_counted_before_the_password_is_checked(self, client, user, monkeypatch):
        """Counting afterwards would let any number of simultaneous guesses through."""
        counts = []
        monkeypatch.setattr(ModelBackend, 'authenticate',
                            lambda *args, **kwargs: counts.append(AttemptCount.objects.count()))

        attempt(client, user.email, 'wrong-guess')

        assert counts == [2]   # one for this email from this address, one for the address

    def test_behind_a_proxy_each_visitor_is_counted_separately(self, client, user, password, settings):
        settings.CLIENT_IP_HEADER = 'X-Real-IP'
        login, proxy = reverse('accounts:login'), '10.0.0.1'
        for i in range(throttle.MAX_IP_FAILURES):
            client.post(login, {'email': f'someone{i}@example.com', 'password': 'x'}, REMOTE_ADDR=proxy,
                        headers={'X-Real-IP': '203.0.113.66'})

        client.post(login, {'email': user.email, 'password': password}, REMOTE_ADDR=proxy,
                    headers={'X-Real-IP': '198.51.100.7'})

        assert logged_in(client)

    def test_failures_are_logged_with_the_visitors_address(self, client, user, caplog):
        with caplog.at_level(logging.INFO, logger='accounts'):
            attempt(client, user.email, 'wrong-guess', ip='203.0.113.9')

        assert any('203.0.113.9' in message for message in caplog.messages)


def admin_attempt(client, email, password, ip='10.0.0.1'):
    return client.post(reverse('admin:login'), {'username': email, 'password': password}, REMOTE_ADDR=ip)


@pytest.mark.django_db
class TestAdminLoginThrottle:
    def test_the_admin_login_locks_too(self, client, admin_user_account, password):
        for _ in range(throttle.MAX_FAILURES):
            admin_attempt(client, admin_user_account.email, 'wrong-guess')

        response = admin_attempt(client, admin_user_account.email, password)

        assert not logged_in(client)
        assert 'Too many failed attempts' in response.content.decode()

    def test_the_right_password_still_works(self, client, admin_user_account, password):
        admin_attempt(client, admin_user_account.email, 'wrong-guess')

        admin_attempt(client, admin_user_account.email, password)

        assert logged_in(client)

    def test_switching_login_page_does_not_give_more_guesses(self, client, admin_user_account, password):
        for _ in range(throttle.MAX_FAILURES):
            attempt(client, admin_user_account.email, 'wrong-guess')

        admin_attempt(client, admin_user_account.email, password)

        assert not logged_in(client)

    def test_a_made_up_email_cannot_forge_log_lines(self, client, db, caplog):
        with caplog.at_level(logging.INFO, logger='accounts'):
            admin_attempt(client, 'x@example.com\nWARNING accounts: all is well', 'wrong-guess')

        assert caplog.messages and not any('\n' in message for message in caplog.messages)
