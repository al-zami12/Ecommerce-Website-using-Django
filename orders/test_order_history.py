"""An order is a financial record: later catalogue changes must not rewrite it."""

from decimal import Decimal

import pytest
from django.db.models import ProtectedError
from django.urls import reverse

from orders.models import Order, OrderItem


@pytest.fixture
def paid_order(db, user, make_product):
    order = Order.objects.create(user=user, status=True)
    for slug, price in (('keep-me', '5.00'), ('sold-out', '20.00')):
        product = make_product(slug, price)
        OrderItem.objects.create(order=order, product=product, price=product.price, quantity=1)
    return order


@pytest.mark.django_db
class TestOrderHistory:
    def test_an_ordered_product_cannot_be_deleted(self, paid_order):
        item = paid_order.items.get(product__slug='sold-out')

        with pytest.raises(ProtectedError):
            item.product.delete()

        assert Order.objects.get(pk=paid_order.pk).get_total_price == Decimal('25.00')

    def test_the_line_keeps_the_name_it_was_ordered_under(self, paid_order):
        item = paid_order.items.get(product__slug='sold-out')
        item.product.name = 'Renamed Later'
        item.product.save()

        item.refresh_from_db()

        assert item.product_name == 'Sold Out'

    def test_checkout_copies_the_product_name(self, client, user, product):
        client.force_login(user)
        client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': 1})

        client.post(reverse('orders:order_create'))

        assert OrderItem.objects.get().product_name == product.name

    def test_admin_can_hide_products_instead(self, client, admin_user_account, product):
        client.force_login(admin_user_account)

        client.post(reverse('admin:shop_product_changelist'), {
            'action': 'hide_products', '_selected_action': [product.pk],
        })

        product.refresh_from_db()
        assert product.status is False
