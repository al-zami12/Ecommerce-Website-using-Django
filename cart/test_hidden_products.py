"""A product hidden (status unticked) after it went into a cart must not be sold."""

import pytest
from django.urls import reverse

from accounts.models import WishlistItem
from cart.utils.cart import CART_SESSION_ID
from orders.models import Order, OrderItem
from orders.testdata import CHECKOUT_ADDRESS
from shop.models import Review


def add(client, product, quantity=1):
    client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': quantity})


def hide(product):
    product.status = False
    product.save()


@pytest.mark.django_db
class TestHiddenProducts:
    def test_cart_drops_a_product_hidden_after_it_was_added(self, client, product):
        add(client, product)
        hide(product)

        response = client.get(reverse('cart:detail'))

        assert 'Your cart is empty' in response.content.decode()
        assert client.session[CART_SESSION_ID] == {}

    def test_checkout_leaves_out_a_hidden_product(self, client, user, product, make_product):
        client.force_login(user)
        still_on_sale = make_product('still-on-sale')
        add(client, product)
        add(client, still_on_sale)
        hide(product)

        client.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        assert list(Order.objects.get().items.values_list('product__slug', flat=True)) == ['still-on-sale']

    def test_checkout_refuses_a_cart_with_only_hidden_products(self, client, user, product):
        client.force_login(user)
        add(client, product)
        hide(product)

        response = client.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        assert response.status_code == 302
        assert response.url == reverse('cart:detail')
        assert not Order.objects.exists()


@pytest.mark.django_db
class TestHiddenProductPage:
    """Hidden may mean "not announced yet", so knowing the address is not enough."""

    def test_strangers_cannot_open_it(self, client, other_user, product):
        hide(product)
        assert client.get(product.get_absolute_url()).status_code == 404

        client.force_login(other_user)
        assert client.get(product.get_absolute_url()).status_code == 404

    def test_strangers_cannot_review_it(self, client, other_user, product):
        hide(product)
        client.force_login(other_user)

        response = client.post(product.get_absolute_url(), {'rating': 1, 'comment': 'Leaked!'})

        assert response.status_code == 404
        assert not Review.objects.exists()

    @pytest.mark.parametrize('link', ['order', 'wishlist', 'review'])
    def test_customers_can_follow_their_own_links_to_it(self, client, user, product, link):
        """My orders, Wishlist and My reviews all link to the product page."""
        if link == 'order':
            OrderItem.objects.create(order=Order.objects.create(user=user), product=product, price=product.price)
        elif link == 'wishlist':
            WishlistItem.objects.create(user=user, product=product)
        else:
            Review.objects.create(user=user, product=product, rating=5, comment='Good')
        hide(product)
        client.force_login(user)

        page = client.get(product.get_absolute_url())

        assert page.status_code == 200
        assert 'no longer available' in page.content.decode()
        assert reverse('cart:cart_add', args=[product.id]) not in page.content.decode()

    def test_staff_can_preview_it(self, client, admin_user_account, product):
        hide(product)
        client.force_login(admin_user_account)

        assert client.get(product.get_absolute_url()).status_code == 200
