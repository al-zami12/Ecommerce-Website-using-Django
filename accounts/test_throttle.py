"""Five wrong passwords lock that email out for 15 minutes; a right one resets the count."""

import pytest
from django.urls import reverse

from accounts import throttle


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
