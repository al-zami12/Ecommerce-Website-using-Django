"""The checkout page: a delivery address is required and copied onto the order."""

import pytest
from django.urls import reverse

from accounts.models import Address
from orders.models import Order
from orders.testdata import CHECKOUT_ADDRESS


@pytest.fixture
def shopper(client, user, product):
    client.force_login(user)
    client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': 1})
    return client


def saved_address(user, **overrides):
    fields = dict(label='Home', recipient_name='Saved Name', phone_number='01811111111', line1='Road 1',
                  city='Chattogram', postal_code='4000', country='Bangladesh')
    fields.update(overrides)
    return Address.objects.create(user=user, **fields)


@pytest.mark.django_db
class TestCheckout:
    def test_empty_cart_goes_back_to_the_cart(self, client, user):
        client.force_login(user)

        assert client.get(reverse('orders:checkout')).url == reverse('cart:detail')

    def test_prefills_the_default_address(self, shopper, user):
        saved_address(user)

        form = shopper.get(reverse('orders:checkout')).context['form']

        assert form.initial['ship_city'] == 'Chattogram'

    def test_another_customers_address_is_never_used(self, shopper, other_user):
        theirs = saved_address(other_user, city='Sylhet')

        form = shopper.get(reverse('orders:checkout') + f'?address={theirs.pk}').context['form']

        assert form.initial.get('ship_city') != 'Sylhet'

    def test_the_order_keeps_a_copy_of_the_address(self, shopper):
        shopper.post(reverse('orders:order_create'), CHECKOUT_ADDRESS)

        order = Order.objects.get()
        assert order.ship_city == 'Dhaka'
        assert order.shipping_lines()[0] == 'Rahim Uddin'

    def test_a_missing_address_shows_errors_and_places_nothing(self, shopper):
        response = shopper.post(reverse('orders:order_create'), {**CHECKOUT_ADDRESS, 'ship_line1': ''})

        assert response.status_code == 200
        assert response.context['form'].errors['ship_line1']
        assert not Order.objects.exists()

    def test_can_save_the_address_to_the_account(self, shopper, user):
        shopper.post(reverse('orders:order_create'), {**CHECKOUT_ADDRESS, 'save_address': 'on'})
        shopper.post(reverse('cart:cart_add', args=[Order.objects.get().items.get().product_id]), {'quantity': 1})
        shopper.post(reverse('orders:order_create'), {**CHECKOUT_ADDRESS, 'save_address': 'on'})

        assert user.addresses.get().city == 'Dhaka'
