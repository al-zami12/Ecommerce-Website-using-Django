"""Coupon codes cannot be found by trying them all."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from orders.models import Coupon, Order, OrderItem
from orders.views import WRONG_COUPONS


@pytest.fixture
def order(user, product):
    order = Order.objects.create(user=user)
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=1)
    now = timezone.now()
    Coupon.objects.create(code='SAVE20', discount=20, status=True, valid_from=now - timedelta(days=1),
                          valid_to=now + timedelta(days=1))
    return order


def try_code(client, order, code):
    return client.post(reverse('orders:coupon_apply', args=[order.id]), {'code': code}, follow=True)


@pytest.mark.django_db
class TestCouponLimit:
    def test_a_right_code_is_refused_after_too_many_wrong_ones(self, client, user, order):
        client.force_login(user)
        for i in range(WRONG_COUPONS.times):
            try_code(client, order, f'GUESS{i}')

        response = try_code(client, order, 'SAVE20')

        order.refresh_from_db()
        assert order.coupon is None
        assert 'Too many wrong codes' in response.content.decode()

    def test_right_codes_do_not_count(self, client, user, order):
        client.force_login(user)
        for _ in range(WRONG_COUPONS.times + 1):
            try_code(client, order, 'SAVE20')

        try_code(client, order, 'WRONG')
        try_code(client, order, 'SAVE20')

        order.refresh_from_db()
        assert order.discount == 20
