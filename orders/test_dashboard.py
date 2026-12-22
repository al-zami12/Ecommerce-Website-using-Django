"""The staff sales dashboard."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from orders.dashboard import nice_ceiling
from orders.models import Order, OrderItem


def paid_order(user, product, quantity, days_ago=0, discount=None, status=Order.Status.PAID):
    order = Order.objects.create(user=user, status=status, discount=discount,
                                 paid_at=timezone.now() - timedelta(days=days_ago))
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=quantity)
    return order


@pytest.mark.django_db
class TestDashboard:
    def test_staff_only(self, client, user):
        url = reverse('orders:dashboard')
        assert client.get(url).status_code == 302          # to the admin login
        client.force_login(user)
        assert client.get(url).status_code == 302

    def test_figures(self, client, admin_user_account, user, make_product):
        product = make_product('ten-taka-thing', '10.00')
        cheap = make_product('cheap-thing', '5.00', stock=2)
        paid_order(user, product, 2)                                      # 2 x 10.00
        paid_order(user, cheap, 4, days_ago=3, discount=50, status=Order.Status.SHIPPED)  # 20.00 - 50%
        paid_order(user, product, 1, days_ago=40, status=Order.Status.DELIVERED)  # outside the window
        Order.objects.create(user=user)                                   # unpaid
        client.force_login(admin_user_account)

        context = client.get(reverse('orders:dashboard')).context

        assert context['revenue'] == Decimal('30.00')
        assert context['order_count'] == 2
        assert context['average_order'] == Decimal('15.00')
        assert context['to_ship'] == 1
        assert len(context['bars']) == 30
        assert context['bars'][-1]['revenue'] == Decimal('20.00')
        assert [row['product_name'] for row in context['best_sellers']] == ['Cheap Thing', product.name]
        assert list(context['low_stock']) == [cheap]

    def test_empty_shop_renders(self, client, admin_user_account):
        client.force_login(admin_user_account)

        page = client.get(reverse('orders:dashboard')).content.decode()

        assert 'No paid orders in this period yet.' in page

    def test_navbar_link_for_staff(self, client, admin_user_account):
        client.force_login(admin_user_account)

        assert reverse('orders:dashboard') in client.get(reverse('shop:home')).content.decode()


@pytest.mark.parametrize('value, top', [(0, 100), (7, 10), (13, 20), (2100, 2500), (2600, 5000), (9999, 10000)])
def test_nice_ceiling(value, top):
    assert nice_ceiling(Decimal(value)) == top


@pytest.mark.django_db
def test_day_labels_never_crowd(client, admin_user_account):
    client.force_login(admin_user_account)

    bars = client.get(reverse('orders:dashboard')).context['bars']

    labelled = [n for n, bar in enumerate(bars) if bar['label']]
    assert labelled == [0, 7, 14, 21, 29]
