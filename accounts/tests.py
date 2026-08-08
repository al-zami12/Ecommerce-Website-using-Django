"""Regression tests for authentication, registration and permissions."""

import pytest
from django.urls import reverse

from accounts.models import User


@pytest.mark.django_db
class TestPermissions:
    def test_ordinary_user_has_no_permissions(self, user):
        """has_perm used to return True for everyone, unconditionally."""
        assert user.has_perm('shop.add_product') is False
        assert user.has_module_perms('shop') is False
        assert user.is_staff is False

    def test_admin_has_permissions(self, admin_user_account):
        assert admin_user_account.has_perm('shop.add_product') is True
        assert admin_user_account.has_module_perms('shop') is True
        assert admin_user_account.is_staff is True


@pytest.mark.django_db
class TestRegistration:
    url = reverse('accounts:register')

    def _payload(self, **overrides):
        payload = {
            'email': 'new@example.com',
            'full_name': 'New Person',
            'phone_number': '0912345678',
            'password1': 'sturdy-test-passphrase-42',
            'password2': 'sturdy-test-passphrase-42',
        }
        payload.update(overrides)
        return payload

    def test_successful_registration_creates_and_logs_in(self, client):
        response = client.post(self.url, self._payload())

        assert response.status_code == 302
        assert User.objects.filter(email='new@example.com').exists()
        assert client.session.get('_auth_user_id')

    def test_duplicate_email_is_a_form_error_not_a_500(self, client, user):
        """This used to raise an unhandled IntegrityError."""
        response = client.post(self.url, self._payload(email=user.email))

        assert response.status_code == 200
        assert User.objects.filter(email=user.email).count() == 1
        assert response.context['form'].errors['email']

    def test_mismatched_passwords_rejected(self, client):
        response = client.post(self.url, self._payload(password2='something-else-entirely'))

        assert response.status_code == 200
        assert not User.objects.filter(email='new@example.com').exists()

    def test_weak_password_rejected(self, client):
        """AUTH_PASSWORD_VALIDATORS were configured but never ran on signup."""
        response = client.post(self.url, self._payload(password1='password', password2='password'))

        assert response.status_code == 200
        assert not User.objects.filter(email='new@example.com').exists()

    def test_password_is_hashed(self, client, password):
        client.post(self.url, self._payload())

        created = User.objects.get(email='new@example.com')
        assert created.password != 'sturdy-test-passphrase-42'
        assert created.check_password('sturdy-test-passphrase-42')


@pytest.mark.django_db
class TestLoginLogout:
    def test_login_succeeds_with_correct_credentials(self, client, user, password):
        response = client.post(reverse('accounts:login'), {'email': user.email, 'password': password})

        assert response.status_code == 302
        assert client.session.get('_auth_user_id') == str(user.pk)

    def test_login_fails_with_wrong_password(self, client, user):
        response = client.post(reverse('accounts:login'), {'email': user.email, 'password': 'wrong-password'})

        assert response.status_code == 200
        assert not client.session.get('_auth_user_id')

    def test_login_honours_safe_next(self, client, user, password, product):
        response = client.post(
            reverse('accounts:login'),
            {'email': user.email, 'password': password, 'next': product.get_absolute_url()},
        )

        assert response.url == product.get_absolute_url()

    def test_login_refuses_offsite_next(self, client, user, password):
        """?next= must not turn the login page into an open redirect."""
        response = client.post(
            reverse('accounts:login'),
            {'email': user.email, 'password': password, 'next': 'https://evil.example/steal'},
        )

        assert response.url == reverse('shop:home')

    def test_logout_rejects_get(self, client, user):
        client.force_login(user)

        response = client.get(reverse('accounts:logout'))

        assert response.status_code == 405
        assert client.session.get('_auth_user_id')

    def test_logout_accepts_post(self, client, user):
        client.force_login(user)

        response = client.post(reverse('accounts:logout'))

        assert response.status_code == 302
        assert not client.session.get('_auth_user_id')
