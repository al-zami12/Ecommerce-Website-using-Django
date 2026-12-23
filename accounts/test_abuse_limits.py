"""Limits on reset emails and new accounts, so neither can be sent or made by the hundred."""

import pytest
from django.core import mail
from django.urls import reverse

from accounts import views
from accounts.models import User


def ask_for_reset(client, email, ip='203.0.113.9'):
    return client.post(reverse('accounts:password_reset'), {'email': email}, REMOTE_ADDR=ip)


@pytest.mark.django_db
class TestPasswordResetLimit:
    def test_one_person_cannot_be_flooded_with_emails(self, client, user):
        for i in range(views.RESETS_PER_EMAIL.times + 5):
            ask_for_reset(client, user.email, ip=f'203.0.113.{i}')   # from many addresses

        assert len(mail.outbox) == views.RESETS_PER_EMAIL.times

    def test_capital_letters_do_not_get_around_it(self, client, user):
        for _ in range(views.RESETS_PER_EMAIL.times):
            ask_for_reset(client, user.email)

        ask_for_reset(client, user.email.upper())

        assert len(mail.outbox) == views.RESETS_PER_EMAIL.times

    def test_the_answer_looks_the_same_when_refused(self, client, user):
        """An error would tell a stranger something about the account."""
        answers = [ask_for_reset(client, user.email) for _ in range(views.RESETS_PER_EMAIL.times + 1)]

        assert {(a.status_code, a.url) for a in answers} == {(302, reverse('accounts:password_reset_done'))}

    def test_one_visitor_cannot_send_to_many_people(self, client, db):
        for i in range(views.RESETS_PER_ADDRESS.times + 5):
            User.objects.create_user(f'person{i}@example.com', 'Person', '1', 'x')
            ask_for_reset(client, f'person{i}@example.com')

        assert len(mail.outbox) == views.RESETS_PER_ADDRESS.times


def sign_up(client, email, ip='203.0.113.9', **changes):
    client.post(reverse('accounts:logout'))
    return client.post(reverse('accounts:register'), {
        'email': email, 'full_name': 'New Person', 'phone_number': '0912345678',
        'password1': 'sturdy-test-passphrase-42', 'password2': 'sturdy-test-passphrase-42', **changes,
    }, REMOTE_ADDR=ip)


@pytest.mark.django_db
class TestSignUpLimit:
    def test_stops_making_accounts_after_the_limit(self, client):
        for i in range(views.SIGN_UPS_PER_ADDRESS.times):
            sign_up(client, f'new{i}@example.com')

        response = sign_up(client, 'one-too-many@example.com')

        assert User.objects.count() == views.SIGN_UPS_PER_ADDRESS.times
        assert response.status_code == 200
        assert 'Too many new accounts' in response.content.decode()

    def test_mistakes_in_the_form_do_not_count(self, client):
        for _ in range(views.SIGN_UPS_PER_ADDRESS.times + 1):
            sign_up(client, 'new@example.com', password2='a-typo')

        sign_up(client, 'new@example.com')

        assert User.objects.filter(email='new@example.com').exists()

    def test_other_visitors_can_still_sign_up(self, client):
        for i in range(views.SIGN_UPS_PER_ADDRESS.times):
            sign_up(client, f'new{i}@example.com')

        sign_up(client, 'someone-else@example.com', ip='198.51.100.7')

        assert User.objects.filter(email='someone-else@example.com').exists()
