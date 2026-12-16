"""Messages read as sentences: the old ones said "login successfully"."""

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse


def texts(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


@pytest.mark.django_db
class TestMessages:
    def test_login_greets_the_customer_by_name(self, client, user, password):
        response = client.post(reverse('accounts:login'), {'email': user.email, 'password': password})

        assert texts(response) == [f'Welcome back, {user.full_name}.']

    def test_wrong_password_message(self, client, user):
        response = client.post(reverse('accounts:login'), {'email': user.email, 'password': 'nope-nope-nope'})

        assert 'That email and password do not match an account.' in response.content.decode()

    def test_logout_message(self, client, user):
        client.force_login(user)

        response = client.post(reverse('accounts:logout'))

        assert texts(response) == ['You have been logged out.']
