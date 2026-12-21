"""Paid orders have a downloadable PDF invoice."""

from io import BytesIO

import pytest
from django.urls import reverse
from pypdf import PdfReader

from orders.models import Order, OrderItem


@pytest.fixture
def paid_order(user, product):
    order = Order.objects.create(user=user, ship_name='Rahim Uddin', ship_line1='House 12', ship_city='Dhaka',
                                 discount=10)
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=3, options='Size: M')
    order.mark_paid()
    return order


def pdf_text(response):
    return ''.join(page.extract_text() for page in PdfReader(BytesIO(response.content)).pages)


@pytest.mark.django_db
class TestInvoice:
    def test_owner_gets_a_pdf_with_the_order_on_it(self, client, user, product, paid_order):
        client.force_login(user)

        response = client.get(reverse('orders:invoice', args=[paid_order.id]))

        assert response['Content-Type'] == 'application/pdf'
        text = pdf_text(response)
        assert f'Invoice for order #{paid_order.id}' in text
        assert f'{product.name} (Size: M)' in text
        assert 'Rahim Uddin' in text
        assert f'BDT {paid_order.get_total_price:,.2f}' in text
        assert 'Coupon (10% off)' in text

    def test_other_customers_cannot_see_it(self, client, other_user, paid_order):
        client.force_login(other_user)

        assert client.get(reverse('orders:invoice', args=[paid_order.id])).status_code == 404

    def test_staff_can(self, client, admin_user_account, paid_order):
        client.force_login(admin_user_account)

        assert client.get(reverse('orders:invoice', args=[paid_order.id])).status_code == 200

    def test_names_with_markup_characters_print_as_typed(self, client, user, make_product):
        client.force_login(user)
        order = Order.objects.create(user=user, ship_name='A <b> & Co', ship_line1='x', ship_city='y')
        OrderItem.objects.create(order=order, product=make_product('salt-pepper', name='Salt & Pepper <set>'),
                                 price='5.00', quantity=1)
        order.mark_paid()

        text = pdf_text(client.get(reverse('orders:invoice', args=[order.id])))

        assert 'Salt & Pepper <set>' in text and 'A <b> & Co' in text

    def test_unpaid_orders_have_none(self, client, user):
        client.force_login(user)
        order = Order.objects.create(user=user)

        assert client.get(reverse('orders:invoice', args=[order.id])).status_code == 404

    def test_order_page_links_to_it(self, client, user, paid_order):
        client.force_login(user)

        page = client.get(reverse('orders:detail', args=[paid_order.id])).content.decode()

        assert reverse('orders:invoice', args=[paid_order.id]) in page
