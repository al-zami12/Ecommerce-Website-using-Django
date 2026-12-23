"""Payment gateway adapters.

A gateway translates between this application and a payment provider. It does
two things and nothing else:

    start(order, callback_url) -> str    where to send the customer next
    verify(request)            -> PaymentResult   did the provider confirm it?

Deliberately, `verify` does not change the order. The view applies the state
transition inside a transaction, so a callback that arrives twice is harmless
and the ownership check lives in one place.

Select an implementation with the PAYMENT_GATEWAY setting.
"""

import json
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from typing import Protocol
from urllib.error import URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen
from uuid import uuid4

from django.conf import settings
from django.core import signing
from django.http import HttpRequest
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.module_loading import import_string

from accounts.limits import Limit
from orders.models import Order, Payment

FAKE_GATEWAY_SALT = 'orders.fake-gateway'
FAKE_GATEWAY_MAX_AGE = 60 * 30

SSLCOMMERZ_SANDBOX_URL = 'https://sandbox.sslcommerz.com'
SSLCOMMERZ_LIVE_URL = 'https://securepay.sslcommerz.com'
# Each call to SSLCOMMERZ keeps one of the few server processes waiting, so
# calls are kept short, and strangers cannot cause them: see validate().
HTTP_TIMEOUT = 10
CHECKS_PER_PAYMENT = Limit('payment-check', 10, timedelta(hours=1))


class GatewayError(Exception):
    """The provider could not be reached or refused to open a payment."""


@dataclass(frozen=True)
class PaymentResult:
    success: bool
    payment: Payment | None = None
    reference: str = ''
    message: str = ''


class PaymentGateway(Protocol):
    def start(self, order: Order, callback_url: str) -> str:
        """Create a payment attempt and return the URL to redirect the customer to."""

    def verify(self, request: HttpRequest) -> PaymentResult:
        """Check the provider's callback. Must not mutate the order."""


class FakeGateway:
    """Development stand-in for a real provider.

    Instead of leaving the site, the customer is sent to a local page with Pay
    and Cancel buttons. Pressing Pay signs the payment token and bounces back to
    the callback, which is the same shape as a real redirect-and-return flow —
    so the checkout code is exercised for real without any credentials.
    """

    def start(self, order: Order, callback_url: str) -> str:
        payment = Payment.objects.create(
            order=order,
            amount=order.get_total_price,
            token=uuid4().hex,
        )
        confirm_url = reverse('orders:fake_gateway', args=[payment.token])
        return f'{confirm_url}?{urlencode({"callback": callback_url})}'

    def verify(self, request: HttpRequest) -> PaymentResult:
        if request.GET.get('Status') != 'OK':
            return PaymentResult(success=False, message='Payment was cancelled.')

        try:
            token = signing.loads(
                request.GET.get('token', ''),
                salt=FAKE_GATEWAY_SALT,
                max_age=FAKE_GATEWAY_MAX_AGE,
            )
        except signing.BadSignature:
            return PaymentResult(success=False, message='Payment could not be verified.')

        payment = Payment.objects.filter(token=token).select_related('order').first()
        if payment is None:
            return PaymentResult(success=False, message='Unknown payment.')

        return PaymentResult(success=True, payment=payment, reference=f'FAKE-{token[:12]}')

    @staticmethod
    def sign(token: str) -> str:
        """Used by the confirm page to produce the callback token."""
        return signing.dumps(token, salt=FAKE_GATEWAY_SALT)


class SslcommerzGateway:
    """SSLCOMMERZ hosted checkout (Bangladesh: cards, bKash, Nagad, banks).

    The customer pays on SSLCOMMERZ's own page and is sent back with a POST to
    `orders:sslcommerz_return`, which forwards only the ids to the normal
    verify view. Nothing in that callback is trusted: `verify` takes the
    val_id, asks the validation API what really happened, and checks that
    answer against the payment stored when the attempt started.
    """

    def start(self, order: Order, callback_url: str) -> str:
        payment = Payment.objects.create(
            order=order,
            amount=order.get_total_price,
            token=uuid4().hex,
        )
        return_url = urljoin(callback_url, reverse('orders:sslcommerz_return'))
        user = order.user

        data = _post_form(f'{self._base_url()}/gwprocess/v4/api.php', {
            'store_id': settings.SSLCOMMERZ_STORE_ID,
            'store_passwd': settings.SSLCOMMERZ_STORE_PASSWORD,
            'total_amount': f'{payment.amount:.2f}',
            'currency': settings.CURRENCY_CODE,
            'tran_id': payment.token,
            'success_url': return_url,
            'fail_url': return_url,
            'cancel_url': return_url,
            # Server-to-server notice, so a payment counts even if the customer
            # closes the tab before being sent back.
            'ipn_url': urljoin(callback_url, reverse('orders:sslcommerz_ipn')),
            'cus_name': user.full_name,
            'cus_email': user.email,
            'cus_phone': user.phone_number,
            # The delivery address copied onto the order at checkout. Orders
            # placed before checkout asked for one fall back to N/A.
            'cus_add1': order.ship_line1 or 'N/A',
            'cus_add2': order.ship_line2,
            'cus_city': order.ship_city or 'N/A',
            'cus_postcode': order.ship_postal_code or 'N/A',
            'cus_country': order.ship_country or 'Bangladesh',
            **self._shipping(order),
            'num_of_item': order.items.count(),
            'product_name': f'Order #{order.id}',
            'product_category': 'general',
            'product_profile': 'general',
        })

        if data.get('status') != 'SUCCESS' or not data.get('GatewayPageURL'):
            payment.status = Payment.Status.FAILED
            payment.save(update_fields=['status', 'updated'])
            raise GatewayError(data.get('failedreason') or 'The payment gateway refused to open a session.')

        return data['GatewayPageURL']

    def verify(self, request: HttpRequest) -> PaymentResult:
        return self.validate(request.GET.get('val_id', ''), request.GET.get('tran_id', ''))

    def validate(self, val_id: str, tran_id: str) -> PaymentResult:
        """Ask SSLCOMMERZ's validation API about `val_id`; trust nothing else.

        Shared by the customer's return (verify) and the IPN, which both carry
        a val_id but nothing either of them says is believed until the API
        confirms it and it matches the stored Payment.

        `tran_id` is our own Payment token, which SSLCOMMERZ sends back. It
        proves nothing, but it cannot be guessed, so requests without a real
        one are turned away here instead of making the shop call SSLCOMMERZ.
        """
        # SSLCOMMERZ only issues a val_id for a completed payment, so a missing
        # one means the customer cancelled or the payment failed.
        if not val_id:
            return PaymentResult(success=False, message='Payment was cancelled or failed.')

        payment = Payment.objects.filter(token=tran_id).select_related('order').first()
        if payment is None:
            return PaymentResult(success=False, message='Unknown payment.')
        if payment.status == Payment.Status.PAID:   # already checked, with the same answer
            return PaymentResult(success=True, payment=payment, reference=payment.reference)
        if not CHECKS_PER_PAYMENT.hit(payment.token):
            return PaymentResult(success=False, message='This payment was checked too often. Please wait an hour.')

        try:
            data = _get_json(f'{self._base_url()}/validator/api/validationserverAPI.php', {
                'val_id': val_id,
                'store_id': settings.SSLCOMMERZ_STORE_ID,
                'store_passwd': settings.SSLCOMMERZ_STORE_PASSWORD,
                'format': 'json',
            })
        except GatewayError:
            return PaymentResult(success=False, message='The payment gateway could not be reached. Please try again.')

        if data.get('status') not in ('VALID', 'VALIDATED'):
            return PaymentResult(success=False, message='The payment gateway did not validate this payment.')

        # The val_id must belong to this payment, not to another one that was paid.
        if data.get('tran_id') != payment.token:
            return PaymentResult(success=False, message='Unknown payment.')

        try:
            paid = Decimal(str(data.get('amount', '')))
        except InvalidOperation:
            paid = None
        if paid != payment.amount:
            return PaymentResult(success=False, message='The amount paid does not match the order.')

        if data.get('currency') != settings.CURRENCY_CODE:
            return PaymentResult(success=False, message='The payment currency does not match the order.')

        return PaymentResult(success=True, payment=payment, reference=data.get('bank_tran_id') or val_id)

    @staticmethod
    def _shipping(order: Order) -> dict:
        if not order.ship_line1:
            return {'shipping_method': 'NO'}
        return {
            'shipping_method': 'YES',
            'ship_name': order.ship_name,
            'ship_add1': order.ship_line1,
            'ship_add2': order.ship_line2,
            'ship_city': order.ship_city,
            'ship_postcode': order.ship_postal_code or 'N/A',
            'ship_country': order.ship_country,
        }

    @staticmethod
    def _base_url() -> str:
        return SSLCOMMERZ_SANDBOX_URL if settings.SSLCOMMERZ_SANDBOX else SSLCOMMERZ_LIVE_URL


def _post_form(url: str, fields: dict) -> dict:
    body = urlencode(fields).encode()
    return _read_json(Request(url, data=body, headers={'Content-Type': 'application/x-www-form-urlencoded'}))


def _get_json(url: str, params: dict) -> dict:
    return _read_json(Request(f'{url}?{urlencode(params)}'))


def _read_json(request: Request) -> dict:
    try:
        with urlopen(request, timeout=HTTP_TIMEOUT) as response:
            data = json.loads(response.read().decode())
    except (URLError, TimeoutError, ValueError) as exc:
        raise GatewayError('The payment gateway could not be reached.') from exc
    return data if isinstance(data, dict) else {}


def get_gateway() -> PaymentGateway:
    return import_string(settings.PAYMENT_GATEWAY)()
