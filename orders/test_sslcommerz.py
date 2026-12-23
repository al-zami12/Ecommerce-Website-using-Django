"""Tests for the SSLCOMMERZ gateway.

No request leaves the machine: the two HTTP helpers in orders.gateways are
replaced with fakes that record what was sent and return canned answers in the
shape SSLCOMMERZ's API uses.
"""

import logging
from decimal import Decimal

import pytest
from django.test import Client
from django.urls import reverse

from orders import gateways
from orders.models import Order, OrderItem, Payment
from orders.views import PAYMENTS_STARTED

STORE_ID = 'teststore01'
STORE_PASSWORD = 'teststore01@ssl'


@pytest.fixture(autouse=True)
def sslcommerz_settings(settings):
    settings.PAYMENT_GATEWAY = 'orders.gateways.SslcommerzGateway'
    settings.SSLCOMMERZ_STORE_ID = STORE_ID
    settings.SSLCOMMERZ_STORE_PASSWORD = STORE_PASSWORD
    settings.SSLCOMMERZ_SANDBOX = True
    settings.CURRENCY_CODE = 'BDT'


@pytest.fixture
def order(db, user, product):
    order = Order.objects.create(user=user)
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=2)
    return order


@pytest.fixture
def fake_api(monkeypatch):
    """Stand-in for SSLCOMMERZ. Set `session` and `validation` to change its answers."""

    class FakeApi:
        session = {'status': 'SUCCESS', 'GatewayPageURL': 'https://sandbox.sslcommerz.com/EasyCheckOut/abc'}
        validation = None
        validation_error = False
        posts = []
        gets = []

        def post_form(self, url, fields):
            self.posts.append((url, fields))
            return self.session

        def get_json(self, url, params):
            self.gets.append((url, params))
            if self.validation_error:
                raise gateways.GatewayError('down')
            return self.validation

    api = FakeApi()
    api.posts, api.gets = [], []
    monkeypatch.setattr(gateways, '_post_form', api.post_form)
    monkeypatch.setattr(gateways, '_get_json', api.get_json)
    return api


def start_payment(client, user, order):
    client.force_login(user)
    return client.post(reverse('orders:payment', args=[order.id]))


def valid_answer(payment, **overrides):
    answer = {
        'status': 'VALID',
        'tran_id': payment.token,
        'amount': f'{payment.amount:.2f}',
        'currency': 'BDT',
        'bank_tran_id': 'BANK123',
    }
    answer.update(overrides)
    return answer


def come_back(client, val_id='VAL1'):
    """The customer returns from SSLCOMMERZ, which adds the two ids to the address."""
    return client.get(reverse('orders:verify'), {'val_id': val_id, 'tran_id': Payment.objects.get().token})


class TestStart:
    def test_redirects_to_the_hosted_payment_page(self, client, user, order, fake_api):
        response = start_payment(client, user, order)

        assert response.status_code == 302
        assert response.url == fake_api.session['GatewayPageURL']

    def test_sends_the_server_side_amount_and_credentials(self, client, user, order, fake_api):
        start_payment(client, user, order)

        url, fields = fake_api.posts[0]
        payment = Payment.objects.get()
        assert url == 'https://sandbox.sslcommerz.com/gwprocess/v4/api.php'
        assert fields['total_amount'] == '39.98'
        assert fields['currency'] == 'BDT'
        assert fields['tran_id'] == payment.token
        assert fields['store_id'] == STORE_ID
        assert fields['store_passwd'] == STORE_PASSWORD
        assert fields['success_url'] == 'http://testserver' + reverse('orders:sslcommerz_return')

    def test_live_mode_uses_the_live_host(self, client, user, order, fake_api, settings):
        settings.SSLCOMMERZ_SANDBOX = False

        start_payment(client, user, order)

        assert fake_api.posts[0][0] == 'https://securepay.sslcommerz.com/gwprocess/v4/api.php'

    def test_a_refused_session_returns_to_the_order(self, client, user, order, fake_api):
        fake_api.session = {'status': 'FAILED', 'failedreason': 'Store Credential Error'}

        response = start_payment(client, user, order)

        assert response.url == reverse('orders:detail', args=[order.id])
        assert Payment.objects.get().status == Payment.Status.FAILED
        order.refresh_from_db()
        assert not order.is_paid


class TestReturn:
    def test_accepts_a_cross_site_post_without_csrf(self, user, order, fake_api):
        client = Client(enforce_csrf_checks=True)
        start_payment(client, user, order)

        response = client.post(reverse('orders:sslcommerz_return'), {
            'val_id': 'VAL1', 'tran_id': 'T1', 'amount': '0.01', 'status': 'VALID',
        })

        assert response.status_code == 302
        assert response.url == reverse('orders:verify') + '?val_id=VAL1&tran_id=T1'

    def test_forwards_nothing_but_the_ids(self, client, fake_api):
        response = client.post(reverse('orders:sslcommerz_return'), {'status': 'CANCELLED', 'amount': '1'})

        assert response.url == reverse('orders:verify') + '?'


class TestVerify:
    def test_valid_payment_marks_the_order_paid(self, client, user, order, fake_api):
        start_payment(client, user, order)
        payment = Payment.objects.get()
        fake_api.validation = valid_answer(payment)

        come_back(client)

        order.refresh_from_db()
        payment.refresh_from_db()
        assert order.is_paid
        assert payment.status == Payment.Status.PAID
        assert payment.reference == 'BANK123'

    def test_asks_the_validation_api_with_the_val_id(self, client, user, order, fake_api):
        start_payment(client, user, order)
        fake_api.validation = valid_answer(Payment.objects.get())

        come_back(client)

        url, params = fake_api.gets[0]
        assert url == 'https://sandbox.sslcommerz.com/validator/api/validationserverAPI.php'
        assert params['val_id'] == 'VAL1'
        assert params['store_id'] == STORE_ID

    def test_cancelled_payment_skips_the_api(self, client, user, order, fake_api):
        start_payment(client, user, order)

        client.get(reverse('orders:verify'), {'tran_id': Payment.objects.get().token})

        order.refresh_from_db()
        assert not order.is_paid
        assert fake_api.gets == []

    @pytest.mark.parametrize('override', [
        {'status': 'INVALID_TRANSACTION'},
        {'amount': '0.01'},
        {'amount': 'not-a-number'},
        {'currency': 'USD'},
        {'tran_id': 'someone-elses-transaction'},
    ])
    def test_a_bad_validation_answer_leaves_the_order_unpaid(self, client, user, order, fake_api, override):
        start_payment(client, user, order)
        fake_api.validation = valid_answer(Payment.objects.get(), **override)

        come_back(client)

        order.refresh_from_db()
        assert not order.is_paid

    def test_unreachable_gateway_leaves_the_order_unpaid(self, client, user, order, fake_api):
        start_payment(client, user, order)
        fake_api.validation_error = True

        response = come_back(client)

        order.refresh_from_db()
        assert response.status_code == 302
        assert not order.is_paid

    def test_another_user_cannot_claim_the_payment(self, client, user, other_user, order, fake_api):
        start_payment(client, user, order)
        fake_api.validation = valid_answer(Payment.objects.get())

        client.force_login(other_user)
        response = come_back(client)

        order.refresh_from_db()
        assert response.status_code == 404
        assert not order.is_paid

    def test_replayed_return_is_harmless(self, client, user, order, fake_api):
        start_payment(client, user, order)
        fake_api.validation = valid_answer(Payment.objects.get())

        come_back(client)
        come_back(client)

        order.refresh_from_db()
        assert order.is_paid
        assert Payment.objects.get().status == Payment.Status.PAID

    def test_amount_is_compared_exactly(self, client, user, order, fake_api):
        start_payment(client, user, order)
        payment = Payment.objects.get()
        assert payment.amount == Decimal('39.98')
        fake_api.validation = valid_answer(payment, amount='39.980')

        come_back(client)

        order.refresh_from_db()
        assert order.is_paid


@pytest.mark.django_db
class TestDeliveryAddress:
    def test_sends_the_orders_delivery_address(self, client, user, order, fake_api):
        Order.objects.filter(pk=order.pk).update(
            ship_name='Rahim Uddin', ship_line1='House 12', ship_city='Dhaka',
            ship_postal_code='1205', ship_country='Bangladesh')

        start_payment(client, user, order)

        _, fields = fake_api.posts[0]
        assert fields['cus_add1'] == 'House 12'
        assert fields['shipping_method'] == 'YES'
        assert fields['ship_name'] == 'Rahim Uddin'
        assert fields['ship_postcode'] == '1205'

    def test_an_order_without_an_address_ships_nothing(self, client, user, order, fake_api):
        start_payment(client, user, order)

        _, fields = fake_api.posts[0]
        assert fields['cus_add1'] == 'N/A'
        assert fields['shipping_method'] == 'NO'


@pytest.mark.django_db
class TestIpn:
    def ipn(self, val_id='VAL-1', tran_id=None):
        # A fresh client: the IPN comes from SSLCOMMERZ's server, with no session.
        if tran_id is None:
            tran_id = Payment.objects.values_list('token', flat=True).first() or 'none'
        return Client(enforce_csrf_checks=True).post(reverse('orders:sslcommerz_ipn'),
                                                     {'val_id': val_id, 'tran_id': tran_id})

    def started(self, client, user, order):
        start_payment(client, user, order)
        return Payment.objects.get(order=order)

    def test_session_asks_for_the_ipn(self, client, user, order, fake_api):
        start_payment(client, user, order)

        _, fields = fake_api.posts[0]
        assert fields['ipn_url'].endswith(reverse('orders:sslcommerz_ipn'))

    def test_a_validated_ipn_marks_the_order_paid(self, client, user, order, fake_api):
        fake_api.validation = valid_answer(self.started(client, user, order))

        response = self.ipn()

        assert response.content == b'OK'
        assert Order.objects.get(pk=order.pk).is_paid
        assert fake_api.gets[0][1]['val_id'] == 'VAL-1'

    def test_an_ipn_the_api_rejects_changes_nothing(self, client, user, order, fake_api):
        self.started(client, user, order)
        fake_api.validation = {'status': 'INVALID_TRANSACTION'}

        assert self.ipn().content == b'IGNORED'
        assert not Order.objects.get(pk=order.pk).is_paid

    def test_ipn_then_browser_return_is_harmless(self, client, user, order, fake_api):
        fake_api.validation = valid_answer(self.started(client, user, order))
        self.ipn()

        response = come_back(client, 'VAL-1')

        assert response.status_code == 302
        assert Payment.objects.get(order=order).status == Payment.Status.PAID

    def test_unavailable_with_the_fake_gateway(self, settings):
        settings.PAYMENT_GATEWAY = 'orders.gateways.FakeGateway'

        assert self.ipn().status_code == 404


@pytest.mark.django_db
class TestFlooding:
    """Every check asks SSLCOMMERZ and keeps a server process waiting, so strangers must not trigger them."""

    def test_a_made_up_notification_never_reaches_sslcommerz(self, client, user, order, fake_api):
        start_payment(client, user, order)

        response = TestIpn().ipn(tran_id='made-up')

        assert response.content == b'IGNORED'
        assert fake_api.gets == []

    def test_one_payment_can_only_be_checked_so_often(self, client, user, order, fake_api):
        start_payment(client, user, order)
        fake_api.validation = {'status': 'INVALID_TRANSACTION'}

        for n in range(gateways.CHECKS_PER_PAYMENT.times + 5):
            TestIpn().ipn(val_id=f'V{n}')

        assert len(fake_api.gets) == gateways.CHECKS_PER_PAYMENT.times

    def test_a_payment_already_confirmed_is_not_checked_again(self, client, user, order, fake_api):
        start_payment(client, user, order)
        fake_api.validation = valid_answer(Payment.objects.get())
        TestIpn().ipn()

        assert TestIpn().ipn().content == b'OK'
        come_back(client)

        assert len(fake_api.gets) == 1

    def test_the_answer_must_be_about_the_same_payment(self, client, user, order, fake_api):
        """A val_id from a cheaper, already paid order must not pay for this one."""
        start_payment(client, user, order)
        paid = Payment.objects.get()
        second = Payment.objects.create(order=order, amount=paid.amount, token='second-attempt')
        fake_api.validation = valid_answer(paid)

        TestIpn().ipn(tran_id=second.token)

        order.refresh_from_db()
        assert not order.is_paid

    def test_a_customer_cannot_start_payments_without_end(self, client, user, order, fake_api):
        for _ in range(PAYMENTS_STARTED.times + 3):
            start_payment(client, user, order)

        assert len(fake_api.posts) == PAYMENTS_STARTED.times

    def test_a_slow_gateway_does_not_hold_a_server_process_for_long(self):
        assert gateways.HTTP_TIMEOUT <= 10

    def test_a_made_up_id_cannot_forge_log_lines(self, client, fake_api, caplog):
        with caplog.at_level(logging.INFO, logger='orders'):
            TestIpn().ipn(tran_id='x\n2026-01-01 INFO orders: Order 7 paid')

        assert caplog.messages and not any('\n' in message for message in caplog.messages)
