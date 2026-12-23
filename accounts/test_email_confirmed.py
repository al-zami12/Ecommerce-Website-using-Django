"""A new customer confirms their email address before placing an order."""

import re

import pytest
from django.contrib import admin
from django.core import mail
from django.urls import reverse

from accounts.models import User
from accounts.views import CONFIRMATIONS_PER_USER
from orders.models import Order
from orders.testdata import CHECKOUT_ADDRESS

EMAIL = 'new@example.com'
PASSWORD = 'sturdy-test-passphrase-42'


def sign_up(client):
    return client.post(reverse('accounts:register'), {
        'email': EMAIL, 'full_name': 'BUY NOW evil.example', 'phone_number': '0912345678',
        'password1': PASSWORD, 'password2': PASSWORD,
    })


def link():
    return re.search(r'https?://[^/]+(/accounts/email/\S+)', mail.outbox[-1].body).group(1)


def order(client, product):
    client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': 1})
    return client.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)


@pytest.mark.django_db
class TestNewCustomers:
    def test_signing_up_sends_a_link(self, client):
        sign_up(client)

        assert mail.outbox[0].to == [EMAIL]
        assert not User.objects.get().email_confirmed

    def test_the_email_repeats_nothing_the_sender_typed(self, client):
        """Otherwise the sign-up form could send adverts to strangers."""
        sign_up(client)

        assert 'evil.example' not in mail.outbox[0].body + mail.outbox[0].subject

    def test_cannot_order_before_confirming(self, client, product):
        sign_up(client)

        response = order(client, product)

        assert response.url == reverse('accounts:profile')
        assert not Order.objects.exists()
        product.refresh_from_db()
        assert product.stock == 50

    def test_the_checkout_page_says_so_too(self, client, product):
        sign_up(client)
        client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': 1})

        page = client.get(reverse('orders:checkout'), follow=True).content.decode()

        assert 'confirm your email address' in page
        assert reverse('accounts:email_resend') in page

    def test_can_order_after_confirming(self, client, product):
        sign_up(client)

        client.post(link())
        order(client, product)

        assert User.objects.get().email_confirmed
        assert Order.objects.count() == 1

    def test_confirming_returns_to_a_waiting_cart(self, client, product):
        sign_up(client)
        client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': 1})

        assert client.post(link()).url == reverse('cart:detail')

    def test_can_be_turned_off(self, client, product, settings):
        settings.REQUIRE_CONFIRMED_EMAIL = False
        sign_up(client)

        order(client, product)

        assert Order.objects.count() == 1

    def test_the_link_can_be_sent_again_a_few_times(self, client):
        sign_up(client)

        for _ in range(CONFIRMATIONS_PER_USER.times + 3):
            client.post(reverse('accounts:email_resend'))

        assert len(mail.outbox) == 1 + CONFIRMATIONS_PER_USER.times

    def test_resetting_the_password_confirms_too(self, client):
        """The reset link was read at that address, which is the same proof."""
        sign_up(client)
        client.post(reverse('accounts:logout'))
        client.post(reverse('accounts:password_reset'), {'email': EMAIL})
        reset = re.search(r'https?://[^/]+(/\S+)', mail.outbox[1].body).group(1)

        client.post(client.get(reset).url, {'new_password1': 'another-sturdy-phrase-9',
                                            'new_password2': 'another-sturdy-phrase-9'})

        assert User.objects.get().email_confirmed


@pytest.mark.django_db
class TestOtherAccounts:
    def test_createsuperuser_needs_no_confirmation(self):
        assert User.objects.create_superuser('boss@example.com', 'Boss', '1', PASSWORD).email_confirmed

    def test_staff_can_confirm_by_hand(self, rf, admin_user_account):
        request = rf.get('/')
        request.user = admin_user_account

        assert 'email_confirmed' in admin.site._registry[User].get_form(request, admin_user_account).base_fields
