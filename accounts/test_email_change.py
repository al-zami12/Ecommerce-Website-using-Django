"""Changing the email address, which is also where password resets go.

Someone using a customer's open session must not be able to move the account to
their own address: it takes the password, a link sent to the new address, and
the old address is told.
"""

import re
from datetime import timedelta

import pytest
from django.core import mail, signing
from django.urls import reverse
from django.utils import timezone

from accounts.forms import CURRENT_PASSWORD
from accounts.models import User

NEW = 'new@example.com'


@pytest.fixture
def logged_in(client, user):
    client.force_login(user)
    return client


def ask(client, password, new_email=NEW):
    return client.post(reverse('accounts:email_change'), {'new_email': new_email, 'current_password': password})


def sent_to(address):
    return [message for message in mail.outbox if message.to == [address]]


def link():
    return re.search(r'https?://[^/]+(/\S+)', sent_to(NEW)[0].body).group(1)


def email_of(user):
    return User.objects.values_list('email', flat=True).get(pk=user.pk)


class TestAskingForTheChange:
    def test_nothing_changes_until_the_new_address_is_confirmed(self, logged_in, user, password):
        ask(logged_in, password)

        assert email_of(user) == 'buyer@example.com'
        assert len(sent_to(NEW)) == 1

    def test_the_old_address_is_told(self, logged_in, user, password):
        ask(logged_in, password)

        assert NEW in sent_to('buyer@example.com')[0].body

    def test_a_wrong_password_sends_nothing(self, logged_in, user):
        response = ask(logged_in, 'not-the-password')

        assert response.context['form'].errors['current_password']
        assert mail.outbox == []

    def test_the_password_cannot_be_guessed_here_either(self, logged_in, user, password):
        for _ in range(CURRENT_PASSWORD.times):
            ask(logged_in, 'not-the-password')

        ask(logged_in, password)

        assert mail.outbox == []

    def test_an_address_in_use_is_a_form_error(self, logged_in, user, other_user, password):
        response = ask(logged_in, password, new_email=other_user.email.upper())

        assert response.context['form'].errors['new_email']
        assert mail.outbox == []

    def test_the_profile_form_no_longer_changes_it(self, logged_in, user):
        logged_in.post(reverse('accounts:profile'), {'full_name': 'X', 'phone_number': '1', 'email': NEW})

        assert email_of(user) == 'buyer@example.com'

    def test_the_profile_page_links_here(self, logged_in):
        assert reverse('accounts:email_change') in logged_in.get(reverse('accounts:profile')).content.decode()


class TestTheLink:
    @pytest.fixture
    def url(self, logged_in, user, password):
        ask(logged_in, password)
        return link()

    def test_confirming_changes_the_address(self, client, user, url):
        client.post(url)

        assert email_of(user) == NEW

    def test_opening_it_changes_nothing_yet(self, client, user, url):
        """Mail scanners open every link in a message; only pressing the button counts."""
        response = client.get(url)

        assert NEW in response.content.decode()
        assert email_of(user) == 'buyer@example.com'

    def test_it_works_once(self, client, user, url):
        client.post(url)
        User.objects.filter(pk=user.pk).update(email='third@example.com')

        client.post(url)

        assert email_of(user) == 'third@example.com'

    def test_changing_the_password_cancels_it(self, client, user, url):
        """What the owner is told to do when the change was not theirs."""
        user.set_password('a-new-sturdy-passphrase-7')
        user.save()

        response = client.post(url)

        assert email_of(user) == 'buyer@example.com'
        assert 'no longer works' in response.content.decode()

    def test_it_expires(self, client, user, url, monkeypatch):
        later = (timezone.now() + timedelta(days=2)).timestamp()
        monkeypatch.setattr(signing.time, 'time', lambda: later)

        client.post(url)

        assert email_of(user) == 'buyer@example.com'

    def test_an_address_taken_in_the_meantime_is_refused(self, client, user, url):
        User.objects.create_user(NEW, 'Someone Else', '1', 'x')

        response = client.post(url)

        assert response.status_code == 200
        assert email_of(user) == 'buyer@example.com'

    def test_a_made_up_link_is_refused(self, client, user):
        response = client.post(reverse('accounts:email_confirm', args=['made:up:token']))

        assert response.status_code == 200
        assert 'no longer works' in response.content.decode()


class TestPasswordChangeNotice:
    new = {'new_password1': 'another-sturdy-passphrase-99', 'new_password2': 'another-sturdy-passphrase-99'}

    def test_changing_the_password_tells_the_owner(self, logged_in, user, password):
        logged_in.post(reverse('accounts:password_change'), {'old_password': password, **self.new})

        assert 'password was changed' in sent_to(user.email)[0].subject

    def test_so_does_resetting_it(self, client, user):
        client.post(reverse('accounts:password_reset'), {'email': user.email})
        reset_link = re.search(r'https?://[^/]+(/\S+)', mail.outbox[0].body).group(1)

        client.post(client.get(reset_link).url, self.new)

        assert 'password was changed' in mail.outbox[1].subject

    def test_the_current_password_cannot_be_guessed(self, logged_in, user, password):
        for _ in range(CURRENT_PASSWORD.times):
            logged_in.post(reverse('accounts:password_change'), {'old_password': 'wrong', **self.new})

        logged_in.post(reverse('accounts:password_change'), {'old_password': password, **self.new})

        user.refresh_from_db()
        assert user.check_password(password)

    def test_a_mail_failure_does_not_undo_the_change(self, logged_in, user, password, monkeypatch):
        def broken(*args, **kwargs):
            raise OSError('mail server down')
        monkeypatch.setattr('accounts.emails.send_mail', broken)

        response = logged_in.post(reverse('accounts:password_change'), {'old_password': password, **self.new})

        assert response.status_code == 302


def test_reset_links_last_an_hour(settings):
    assert settings.PASSWORD_RESET_TIMEOUT == 60 * 60
