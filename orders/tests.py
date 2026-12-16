"""Regression tests for checkout, coupons and payment.

The security-relevant ones are TestOrderOwnership (IDOR) and TestPayment
(price tampering, shared global state, replayed callbacks).
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from cart.utils.cart import CART_SESSION_ID
from orders.models import Coupon, Order, OrderItem, Payment
from orders.testdata import CHECKOUT_ADDRESS


@pytest.fixture
def valid_coupon(db):
    now = timezone.now()
    return Coupon.objects.create(
        code='SAVE20',
        valid_from=now - timedelta(days=1),
        valid_to=now + timedelta(days=1),
        discount=20,
        status=True,
    )


@pytest.fixture
def order(db, user, product):
    order = Order.objects.create(user=user)
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=2)
    return order


def fill_cart(client, product, quantity=2):
    client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': quantity})


@pytest.mark.django_db
class TestOrderCreate:
    def test_requires_login(self, client, product):
        response = client.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        assert response.status_code == 302
        assert reverse('accounts:login') in response.url

    def test_rejects_get(self, client, user):
        client.force_login(user)

        response = client.get(reverse('orders:order_create'))

        assert response.status_code == 405
        assert Order.objects.count() == 0

    def test_creates_order_from_cart(self, client, user, product):
        client.force_login(user)
        fill_cart(client, product, quantity=2)

        response = client.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        created = Order.objects.get()
        assert response.status_code == 302
        assert created.user == user
        assert created.items.get().quantity == 2

    def test_empties_the_cart(self, client, user, product):
        """Leaving the cart full allowed a second checkout to duplicate the order."""
        client.force_login(user)
        fill_cart(client, product)

        client.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        assert client.session.get(CART_SESSION_ID, {}) == {}

    def test_rejects_an_empty_cart(self, client, user):
        client.force_login(user)

        response = client.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        assert response.status_code == 302
        assert response.url == reverse('cart:detail')
        assert Order.objects.count() == 0

    def test_prices_come_from_the_product_not_the_session(self, client, user, product):
        client.force_login(user)
        fill_cart(client, product)

        session = client.session
        session[CART_SESSION_ID][str(product.id)]['price'] = '0.01'
        session.save()

        client.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        assert Order.objects.get().items.get().price == product.price


@pytest.mark.django_db
class TestOrderOwnership:
    """Every order view used to look orders up by id alone."""

    def test_cannot_view_another_users_order(self, client, other_user, order):
        client.force_login(other_user)

        response = client.get(reverse('orders:detail', args=[order.id]))

        assert response.status_code == 404

    def test_cannot_pay_another_users_order(self, client, other_user, order):
        client.force_login(other_user)

        response = client.post(reverse('orders:payment', args=[order.id]))

        assert response.status_code == 404
        assert Payment.objects.count() == 0

    def test_cannot_coupon_another_users_order(self, client, other_user, order, valid_coupon):
        client.force_login(other_user)

        response = client.post(reverse('orders:coupon_apply', args=[order.id]), {'code': valid_coupon.code})

        assert response.status_code == 404
        order.refresh_from_db()
        assert order.discount is None

    def test_owner_can_view_their_order(self, client, user, order):
        client.force_login(user)

        response = client.get(reverse('orders:detail', args=[order.id]))

        assert response.status_code == 200


@pytest.mark.django_db
class TestCoupons:
    def test_valid_coupon_reduces_the_total(self, client, user, order, valid_coupon):
        client.force_login(user)

        client.post(reverse('orders:coupon_apply', args=[order.id]), {'code': valid_coupon.code})

        order.refresh_from_db()
        assert order.discount == 20
        assert order.coupon == valid_coupon
        assert order.get_subtotal == Decimal('39.98')
        assert order.get_discount() == Decimal('8.00')
        assert order.get_total_price == Decimal('31.98')

    def test_code_match_is_case_insensitive(self, client, user, order, valid_coupon):
        client.force_login(user)

        client.post(reverse('orders:coupon_apply', args=[order.id]), {'code': 'save20'})

        order.refresh_from_db()
        assert order.coupon == valid_coupon

    def test_expired_coupon_rejected(self, client, user, order):
        now = timezone.now()
        Coupon.objects.create(
            code='OLD', valid_from=now - timedelta(days=10),
            valid_to=now - timedelta(days=1), discount=50, status=True,
        )
        client.force_login(user)

        client.post(reverse('orders:coupon_apply', args=[order.id]), {'code': 'OLD'})

        order.refresh_from_db()
        assert order.discount is None

    def test_inactive_coupon_rejected(self, client, user, order):
        now = timezone.now()
        Coupon.objects.create(
            code='OFF', valid_from=now - timedelta(days=1),
            valid_to=now + timedelta(days=1), discount=50, status=False,
        )
        client.force_login(user)

        client.post(reverse('orders:coupon_apply', args=[order.id]), {'code': 'OFF'})

        order.refresh_from_db()
        assert order.discount is None

    def test_unknown_coupon_redirects_instead_of_erroring(self, client, user, order):
        client.force_login(user)

        response = client.post(reverse('orders:coupon_apply', args=[order.id]), {'code': 'NOPE'})

        assert response.status_code == 302

    def test_blank_code_returns_a_response(self, client, user, order):
        """An invalid form used to fall off the end of the view and return None."""
        client.force_login(user)

        response = client.post(reverse('orders:coupon_apply', args=[order.id]), {'code': ''})

        assert response.status_code == 302

    def test_coupon_refused_on_a_paid_order(self, client, user, order, valid_coupon):
        order.status = Order.Status.PAID
        order.save()
        client.force_login(user)

        client.post(reverse('orders:coupon_apply', args=[order.id]), {'code': valid_coupon.code})

        order.refresh_from_db()
        assert order.discount is None


@pytest.mark.django_db
class TestPayment:
    def test_amount_is_computed_from_the_order(self, client, user, order):
        """The amount used to be read from a <price> URL segment."""
        client.force_login(user)

        client.post(reverse('orders:payment', args=[order.id]))

        assert Payment.objects.get().amount == order.get_total_price == Decimal('39.98')

    def test_no_url_accepts_a_client_supplied_price(self, client, user, order):
        client.force_login(user)

        response = client.post(f'/orders/payment/{order.id}/1/')

        assert response.status_code == 404

    def test_payment_requires_post(self, client, user, order):
        client.force_login(user)

        response = client.get(reverse('orders:payment', args=[order.id]))

        assert response.status_code == 405

    def test_full_flow_marks_the_order_paid(self, client, user, order):
        client.force_login(user)

        gateway_url = client.post(reverse('orders:payment', args=[order.id])).url
        confirm = client.post(gateway_url, {'callback': _callback(gateway_url), 'pay': '1'})
        client.get(confirm.url)

        order.refresh_from_db()
        assert order.is_paid
        assert Payment.objects.get().status == Payment.Status.PAID

    def test_cancelling_leaves_the_order_unpaid(self, client, user, order):
        client.force_login(user)

        gateway_url = client.post(reverse('orders:payment', args=[order.id])).url
        cancelled = client.post(gateway_url, {'callback': _callback(gateway_url), 'cancel': '1'})
        client.get(cancelled.url)

        order.refresh_from_db()
        assert not order.is_paid
        assert Payment.objects.get().status == Payment.Status.FAILED

    def test_replayed_callback_is_harmless(self, client, user, order):
        client.force_login(user)
        gateway_url = client.post(reverse('orders:payment', args=[order.id])).url
        confirm = client.post(gateway_url, {'callback': _callback(gateway_url), 'pay': '1'})
        client.get(confirm.url)

        client.get(confirm.url)

        order.refresh_from_db()
        assert order.is_paid
        assert Payment.objects.count() == 1

    def test_forged_token_is_rejected(self, client, user, order):
        client.force_login(user)
        client.post(reverse('orders:payment', args=[order.id]))

        response = client.get(reverse('orders:verify'), {'Status': 'OK', 'token': 'not-a-signed-token'})

        order.refresh_from_db()
        assert response.status_code == 302
        assert not order.is_paid

    def test_another_user_cannot_open_the_gateway_page(self, client, user, other_user, order):
        client.force_login(user)
        gateway_url = client.post(reverse('orders:payment', args=[order.id])).url

        client.force_login(other_user)
        response = client.get(gateway_url)

        assert response.status_code == 404

    def test_paying_twice_is_refused_at_the_start(self, client, user, order):
        order.status = Order.Status.PAID
        order.save()
        client.force_login(user)

        response = client.post(reverse('orders:payment', args=[order.id]))

        assert response.url == reverse('orders:detail', args=[order.id])
        assert Payment.objects.count() == 0

    def test_total_change_after_start_invalidates_the_attempt(self, client, user, order, valid_coupon):
        """The authorised amount and the final amount must agree."""
        client.force_login(user)
        gateway_url = client.post(reverse('orders:payment', args=[order.id])).url
        confirm = client.post(gateway_url, {'callback': _callback(gateway_url), 'pay': '1'})

        order.coupon = valid_coupon
        order.discount = valid_coupon.discount
        order.save()
        client.get(confirm.url)

        order.refresh_from_db()
        assert not order.is_paid
        assert Payment.objects.get().status == Payment.Status.FAILED


def _callback(gateway_url):
    """The absolute callback URL the payment view embedded in the gateway link."""
    return 'http://testserver' + reverse('orders:verify')
