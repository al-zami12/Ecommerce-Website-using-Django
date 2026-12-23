"""Unpaid orders hold stock, so one person can only have a few, and never for long."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from orders.models import Order, OrderItem, Payment
from orders.services import MAX_UNPAID_ORDERS, expire_unpaid_orders, reserve_stock
from orders.testdata import CHECKOUT_ADDRESS
from shop.models import Product


def stock(product):
    return Product.objects.get(pk=product.pk).stock


def placed(user, product, hours_ago=0.0, quantity=2):
    order = Order.objects.create(user=user)
    OrderItem.objects.create(order=order, product=product, price=product.price, quantity=quantity)
    reserve_stock(order)
    Order.objects.filter(pk=order.pk).update(created=timezone.now() - timedelta(hours=hours_ago))
    return order


@pytest.fixture
def shopper(client, user):
    client.force_login(user)
    return client


def buy(client, product, quantity=1):
    client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': quantity})
    return client.post(reverse('orders:order_create'), CHECKOUT_ADDRESS, follow=True)


@pytest.mark.django_db
class TestLimitPerCustomer:
    def test_no_more_than_a_few_at_once(self, shopper, product):
        for _ in range(MAX_UNPAID_ORDERS):
            buy(shopper, product)

        response = buy(shopper, product)

        assert Order.objects.count() == MAX_UNPAID_ORDERS
        assert stock(product) == 50 - MAX_UNPAID_ORDERS
        assert 'unpaid orders' in response.content.decode()
        assert shopper.session['cart']   # the cart survives

    def test_paying_or_cancelling_one_makes_room(self, shopper, user, product):
        orders = [placed(user, product) for _ in range(MAX_UNPAID_ORDERS)]
        orders[0].mark_paid()

        buy(shopper, product)

        assert Order.objects.count() == MAX_UNPAID_ORDERS + 1

    def test_other_customers_are_not_affected(self, shopper, other_user, product):
        for _ in range(MAX_UNPAID_ORDERS):
            placed(other_user, product)

        buy(shopper, product)

        assert Order.objects.count() == MAX_UNPAID_ORDERS + 1

    def test_expired_ones_do_not_count(self, shopper, user, product, settings):
        for _ in range(MAX_UNPAID_ORDERS):
            placed(user, product, hours_ago=settings.UNPAID_ORDER_HOURS + 1)

        buy(shopper, product)

        assert Order.objects.filter(status=Order.Status.PENDING).count() == 1


@pytest.mark.django_db
class TestStockComesBackOnItsOwn:
    """The scheduled expire_orders command is easy to forget, so shoppers trigger it too."""

    @pytest.fixture
    def sold_out(self, other_user, make_product, settings):
        product = make_product('widget', stock=4)
        placed(other_user, product, hours_ago=settings.UNPAID_ORDER_HOURS + 0.1, quantity=4)
        return product

    def test_when_a_sold_out_page_is_opened(self, client, sold_out):
        page = client.get(sold_out.get_absolute_url())

        assert stock(sold_out) == 4
        assert page.context['product'].stock == 4

    def test_when_more_is_wanted_than_is_left(self, shopper, sold_out):
        Product.objects.filter(pk=sold_out.pk).update(stock=1)

        shopper.post(reverse('cart:cart_add', args=[sold_out.id]), {'quantity': 3})

        assert shopper.session['cart'][str(sold_out.id)]['quantity'] == 3

    def test_an_order_still_in_time_keeps_its_stock(self, client, other_user, make_product):
        product = make_product('widget', stock=4)
        placed(other_user, product, quantity=4)

        client.get(product.get_absolute_url())

        assert stock(product) == 0


@pytest.mark.django_db
class TestExpiry:
    def test_starting_a_payment_again_and_again_does_not_hold_stock_forever(self, user, make_product, settings):
        product = make_product('widget', stock=10)
        order = placed(user, product, hours_ago=settings.UNPAID_ORDER_HOURS + 1.1)
        Payment.objects.create(order=order, amount=1, token='just-now')

        expire_unpaid_orders()

        assert stock(product) == 10

    def test_can_be_limited_to_one_product(self, user, make_product, settings):
        first, second = make_product('first', stock=10), make_product('second', stock=10)
        for product in (first, second):
            placed(user, product, hours_ago=settings.UNPAID_ORDER_HOURS + 1)

        assert expire_unpaid_orders(product=first) == 1
        assert (stock(first), stock(second)) == (10, 8)

    def test_the_order_page_says_when_to_pay_by(self, shopper, user, product):
        order = placed(user, product)

        page = shopper.get(reverse('orders:detail', args=[order.id])).content.decode()

        assert 'Please pay before' in page
