"""Capital letters in an email address never make a second account or stop a login."""

import importlib

import pytest
from django.apps import apps
from django.db import connection
from django.urls import reverse

from accounts.models import User

lowercase_emails = importlib.import_module('accounts.migrations.0004_lowercase_emails').lowercase_emails


@pytest.mark.django_db
class TestEmailCase:
    def test_the_same_address_in_capitals_cannot_register_again(self, client, user):
        response = client.post(reverse('accounts:register'), {
            'email': 'BUYER@example.com', 'full_name': 'Copy', 'phone_number': '1',
            'password1': 'sturdy-test-passphrase-42', 'password2': 'sturdy-test-passphrase-42',
        })

        assert response.context['form'].errors['email']
        assert User.objects.count() == 1

    def test_logging_in_with_capitals_works(self, client, user, password):
        client.post(reverse('accounts:login'), {'email': 'Buyer@Example.com', 'password': password})

        assert client.session['_auth_user_id'] == str(user.pk)

    def test_an_address_is_stored_in_lower_case(self, db):
        created = User.objects.create_user('Some.One@Example.com', 'Some One', '1', 'x')

        assert created.email == 'some.one@example.com'
        assert User.objects.get().email == 'some.one@example.com'


def store_exactly(user, email):
    """Put an address in the table as an older version of the shop would have."""
    with connection.cursor() as cursor:
        cursor.execute('UPDATE accounts_user SET email = %s WHERE id = %s', [email, user.pk])


@pytest.mark.django_db
class TestExistingAccounts:
    def test_the_migration_lowercases_them(self, user):
        store_exactly(user, 'Buyer@Example.com')

        lowercase_emails(apps, None)

        assert User.objects.values_list('email', flat=True).get() == 'buyer@example.com'

    def test_it_leaves_a_clash_for_a_person_to_sort_out(self, user, other_user, capsys):
        store_exactly(other_user, 'BUYER@example.com')

        lowercase_emails(apps, None)

        assert set(User.objects.values_list('email', flat=True)) == {'buyer@example.com', 'BUYER@example.com'}
        assert f'account {other_user.pk}' in capsys.readouterr().out
