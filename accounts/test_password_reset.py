"""Forgot password: a one-time link by email lets a customer choose a new password."""

import re

import pytest
from django.core import mail
from django.urls import reverse

NEW_PASSWORD = 'brand-new-passphrase-77'


def request_reset(client, email):
    return client.post(reverse('accounts:password_reset'), {'email': email})


def link_from(message):
    return re.search(r'https?://[^/]+(/\S+)', message.body).group(1)


@pytest.mark.django_db
class TestPasswordReset:
    def test_login_page_links_to_it(self, client):
        assert reverse('accounts:password_reset') in client.get(reverse('accounts:login')).content.decode()

    def test_sends_a_link_to_a_registered_email(self, client, user):
        response = request_reset(client, user.email)

        assert response.url == reverse('accounts:password_reset_done')
        assert len(mail.outbox) == 1
        assert mail.outbox[0].to == [user.email]
        assert user.full_name in mail.outbox[0].body

    def test_unknown_email_gets_the_same_page_and_no_mail(self, client):
        response = request_reset(client, 'nobody@example.com')

        assert response.url == reverse('accounts:password_reset_done')   # no account enumeration
        assert mail.outbox == []

    def test_the_link_sets_a_new_password_once(self, client, user):
        request_reset(client, user.email)
        link = link_from(mail.outbox[0])

        form_url = client.get(link).url     # Django swaps the token for a session key
        client.post(form_url, {'new_password1': NEW_PASSWORD, 'new_password2': NEW_PASSWORD})

        user.refresh_from_db()
        assert user.check_password(NEW_PASSWORD)
        assert not client.get(link, follow=True).context['validlink']
