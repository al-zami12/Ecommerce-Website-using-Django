"""Tests for the customer account section under /accounts/.

The security-relevant ones are the ownership tests (another user's id must be a
404, never a page) and TestPaymentMethods' refusal to accept a card number.
"""

import io
from datetime import date
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.urls import reverse

from accounts.models import Address, PaymentMethod, User, WishlistItem
from orders.models import Order, OrderItem
from shop.models import Review

NEXT_YEAR = date.today().year + 1

ACCOUNT_PAGES = [
    ('accounts:overview', []),
    ('accounts:profile', []),
    ('accounts:password_change', []),
    ('accounts:orders', []),
    ('accounts:addresses', []),
    ('accounts:address_add', []),
    ('accounts:payment_methods', []),
    ('accounts:payment_method_add', []),
    ('accounts:wishlist', []),
    ('accounts:reviews', []),
]


def make_address(user, label='Home', **kwargs):
    fields = dict(
        recipient_name='Buyer One', phone_number='01700000000', line1='12 Lake Road',
        city='Dhaka', postal_code='1205', country='Bangladesh',
    )
    fields.update(kwargs)
    return Address.objects.create(user=user, label=label, **fields)


def make_card(user, last4='4242', **kwargs):
    fields = dict(kind=PaymentMethod.Kind.CARD, brand=PaymentMethod.Brand.VISA, exp_month=12, exp_year=NEXT_YEAR)
    fields.update(kwargs)
    return PaymentMethod.objects.create(user=user, last4=last4, **fields)


ADDRESS_POST = {
    'label': 'Office', 'recipient_name': 'Buyer One', 'phone_number': '01800000000',
    'line1': '5 Gulshan Avenue', 'line2': 'Level 3', 'city': 'Dhaka', 'postal_code': '1212',
    'country': 'Bangladesh',
}


@pytest.fixture
def logged_in(client, user):
    client.force_login(user)
    return client


# --------------------------------------------------------------------- access

class TestAccess:
    @pytest.mark.parametrize('name,args', ACCOUNT_PAGES)
    def test_anonymous_visitor_is_sent_to_login(self, client, db, name, args):
        url = reverse(name, args=args)
        response = client.get(url)
        assert response.status_code == 302
        assert response.url.startswith(reverse('accounts:login'))
        assert 'next=' in response.url

    @pytest.mark.parametrize('name,args', ACCOUNT_PAGES)
    def test_every_page_renders_for_its_owner(self, logged_in, name, args):
        response = logged_in.get(reverse(name, args=args))
        assert response.status_code == 200
        # Every page shares the sidebar, so each one links to all the others.
        assert reverse('accounts:wishlist').encode() in response.content

    def test_navbar_links_to_the_account_for_logged_in_users(self, logged_in, product):
        response = logged_in.get(reverse('shop:home'))
        assert f'href="{reverse("accounts:overview")}"'.encode() in response.content

    def test_navbar_hides_the_account_link_from_visitors(self, client, product):
        response = client.get(reverse('shop:home'))
        # Exact href: '/accounts/' alone would also match the login link.
        assert f'href="{reverse("accounts:overview")}"'.encode() not in response.content

    def test_navbar_links_to_the_admin_for_admins(self, client, admin_user_account):
        client.force_login(admin_user_account)
        response = client.get(reverse('shop:home'))
        assert f'href="{reverse("admin:index")}"'.encode() in response.content

    def test_navbar_hides_the_admin_link_from_customers(self, logged_in):
        response = logged_in.get(reverse('shop:home'))
        assert f'href="{reverse("admin:index")}"'.encode() not in response.content


# --------------------------------------------------------------------- overview and orders

class TestOverviewAndOrders:
    def test_overview_shows_counts_and_default_address(self, logged_in, user, product):
        make_address(user, label='Home')
        WishlistItem.objects.create(user=user, product=product)
        response = logged_in.get(reverse('accounts:overview'))
        assert response.context['counts']['wishlist'] == 1
        assert response.context['counts']['addresses'] == 1
        assert response.context['default_address'].label == 'Home'

    def test_orders_page_lists_only_my_orders(self, logged_in, user, other_user, product):
        mine = Order.objects.create(user=user)
        OrderItem.objects.create(order=mine, product=product, price=product.price, quantity=1)
        theirs = Order.objects.create(user=other_user)
        response = logged_in.get(reverse('accounts:orders'))
        assert list(response.context['orders']) == [mine]
        assert reverse('orders:detail', args=[mine.id]).encode() in response.content
        assert reverse('orders:detail', args=[theirs.id]).encode() not in response.content

    def test_orders_page_shows_paid_and_unpaid(self, logged_in, user, product):
        paid = Order.objects.create(user=user, status=Order.Status.PAID)
        OrderItem.objects.create(order=paid, product=product, price=Decimal('10.00'), quantity=2)
        Order.objects.create(user=user)
        response = logged_in.get(reverse('accounts:orders'))
        assert b'Paid' in response.content
        assert b'Awaiting payment' in response.content
        assert b'20.00' in response.content


# --------------------------------------------------------------------- profile and password

class TestProfile:
    def test_updates_name_email_and_phone(self, logged_in, user):
        response = logged_in.post(reverse('accounts:profile'), {
            'full_name': 'New Name', 'email': 'new@example.com', 'phone_number': '01999999999',
        })
        assert response.status_code == 302
        user.refresh_from_db()
        assert (user.full_name, user.email, user.phone_number) == ('New Name', 'new@example.com', '01999999999')

    def test_taken_email_is_a_form_error(self, logged_in, user, other_user):
        response = logged_in.post(reverse('accounts:profile'), {
            'full_name': 'X', 'email': other_user.email, 'phone_number': '1',
        })
        assert response.status_code == 200
        assert 'email' in response.context['form'].errors
        user.refresh_from_db()
        assert user.email == 'buyer@example.com'

    def test_cannot_promote_yourself_to_admin(self, logged_in, user):
        logged_in.post(reverse('accounts:profile'), {
            'full_name': 'X', 'email': user.email, 'phone_number': '1', 'is_admin': 'on',
        })
        user.refresh_from_db()
        assert user.is_admin is False


class TestPasswordChange:
    def test_change_keeps_the_user_logged_in(self, logged_in, user, password):
        new = 'another-sturdy-passphrase-99'
        response = logged_in.post(reverse('accounts:password_change'), {
            'old_password': password, 'new_password1': new, 'new_password2': new,
        })
        assert response.status_code == 302
        user.refresh_from_db()
        assert user.check_password(new)
        # Still logged in: the session hash was refreshed.
        assert logged_in.get(reverse('accounts:overview')).status_code == 200

    def test_wrong_old_password_is_rejected(self, logged_in, user, password):
        logged_in.post(reverse('accounts:password_change'), {
            'old_password': 'wrong', 'new_password1': 'x-very-new-pass-1', 'new_password2': 'x-very-new-pass-1',
        })
        user.refresh_from_db()
        assert user.check_password(password)


# --------------------------------------------------------------------- addresses

class TestAddressDefaults:
    def test_first_address_becomes_default(self, user):
        assert make_address(user).is_default

    def test_second_address_is_not_default(self, user):
        make_address(user, 'Home')
        assert not make_address(user, 'Office').is_default

    def test_making_one_default_clears_the_old_default(self, user):
        home = make_address(user, 'Home')
        office = make_address(user, 'Office')
        office.is_default = True
        office.save()
        home.refresh_from_db()
        assert not home.is_default and office.is_default

    def test_deleting_the_default_promotes_another(self, user):
        home = make_address(user, 'Home')
        office = make_address(user, 'Office')
        home.delete()
        office.refresh_from_db()
        assert office.is_default

    def test_defaults_are_per_user(self, user, other_user):
        assert make_address(user).is_default
        assert make_address(other_user).is_default

    def test_database_refuses_two_defaults(self, user):
        make_address(user, 'Home')
        office = make_address(user, 'Office')
        with pytest.raises(IntegrityError), transaction.atomic():
            Address.objects.filter(pk=office.pk).update(is_default=True)


class TestAddressViews:
    def test_add_saves_for_the_current_user(self, logged_in, user):
        response = logged_in.post(reverse('accounts:address_add'), ADDRESS_POST)
        assert response.status_code == 302
        address = Address.objects.get()
        assert address.user == user and address.label == 'Office'

    def test_add_ignores_a_posted_user(self, logged_in, user, other_user):
        logged_in.post(reverse('accounts:address_add'), {**ADDRESS_POST, 'user': other_user.pk})
        assert Address.objects.get().user == user

    def test_edit(self, logged_in, user):
        address = make_address(user)
        logged_in.post(reverse('accounts:address_edit', args=[address.pk]), {**ADDRESS_POST, 'city': 'Chattogram'})
        address.refresh_from_db()
        assert address.city == 'Chattogram'

    def test_make_default(self, logged_in, user):
        home = make_address(user, 'Home')
        office = make_address(user, 'Office')
        logged_in.post(reverse('accounts:address_default', args=[office.pk]))
        home.refresh_from_db()
        office.refresh_from_db()
        assert office.is_default and not home.is_default

    def test_delete_requires_post(self, logged_in, user):
        address = make_address(user)
        response = logged_in.get(reverse('accounts:address_delete', args=[address.pk]))
        assert response.status_code == 405
        assert Address.objects.filter(pk=address.pk).exists()

    def test_delete(self, logged_in, user):
        address = make_address(user)
        logged_in.post(reverse('accounts:address_delete', args=[address.pk]))
        assert not Address.objects.filter(pk=address.pk).exists()

    @pytest.mark.parametrize('name,method', [
        ('accounts:address_edit', 'get'),
        ('accounts:address_edit', 'post'),
        ('accounts:address_delete', 'post'),
        ('accounts:address_default', 'post'),
    ])
    def test_another_users_address_is_a_404(self, logged_in, other_user, name, method):
        theirs = make_address(other_user)
        response = getattr(logged_in, method)(reverse(name, args=[theirs.pk]), ADDRESS_POST)
        assert response.status_code == 404
        theirs.refresh_from_db()
        assert theirs.line1 == '12 Lake Road'

    def test_list_shows_only_mine(self, logged_in, user, other_user):
        make_address(user, 'Mine')
        make_address(other_user, 'Theirs')
        response = logged_in.get(reverse('accounts:addresses'))
        assert [a.label for a in response.context['addresses']] == ['Mine']


# --------------------------------------------------------------------- payment methods

CARD_POST = {'kind': 'card', 'brand': 'visa', 'nickname': 'Salary card', 'last4': '4242',
             'exp_month': '12', 'exp_year': str(NEXT_YEAR)}
BKASH_POST = {'kind': 'bkash', 'brand': '', 'nickname': 'My bKash', 'last4': '5678',
              'exp_month': '', 'exp_year': ''}


class TestPaymentMethods:
    def test_add_card(self, logged_in, user):
        response = logged_in.post(reverse('accounts:payment_method_add'), CARD_POST)
        assert response.status_code == 302
        card = PaymentMethod.objects.get()
        assert (card.user, card.last4, card.is_default) == (user, '4242', True)

    def test_str_masks_everything_but_the_last_four(self, user):
        assert str(make_card(user)) == 'Visa •••• 4242'

    def test_full_card_number_is_refused(self, logged_in):
        response = logged_in.post(reverse('accounts:payment_method_add'),
                                  {**CARD_POST, 'last4': '4242424242424242'})
        assert response.status_code == 200
        assert 'last4' in response.context['form'].errors
        assert not PaymentMethod.objects.exists()

    @pytest.mark.parametrize('last4', ['42a2', '424', ' 4242'])
    def test_last4_must_be_four_digits(self, logged_in, last4):
        response = logged_in.post(reverse('accounts:payment_method_add'), {**CARD_POST, 'last4': last4})
        assert 'last4' in response.context['form'].errors

    def test_form_has_no_field_for_a_card_number_or_cvv(self, logged_in):
        response = logged_in.get(reverse('accounts:payment_method_add'))
        fields = set(response.context['form'].fields)
        assert fields == {'kind', 'brand', 'nickname', 'last4', 'exp_month', 'exp_year'}

    def test_card_needs_brand_and_expiry(self, logged_in):
        response = logged_in.post(reverse('accounts:payment_method_add'),
                                  {**CARD_POST, 'brand': '', 'exp_month': '', 'exp_year': ''})
        errors = response.context['form'].errors
        assert {'brand', 'exp_month', 'exp_year'} <= set(errors)

    def test_expired_card_is_refused(self, logged_in):
        response = logged_in.post(reverse('accounts:payment_method_add'),
                                  {**CARD_POST, 'exp_month': '1', 'exp_year': '2020'})
        assert response.context['form'].errors
        assert not PaymentMethod.objects.exists()

    def test_implausible_expiry_year_is_refused(self, logged_in):
        response = logged_in.post(reverse('accounts:payment_method_add'), {**CARD_POST, 'exp_year': '2099'})
        assert 'exp_year' in response.context['form'].errors

    def test_wallet_drops_card_only_fields(self, logged_in):
        logged_in.post(reverse('accounts:payment_method_add'),
                       {**BKASH_POST, 'brand': 'visa', 'exp_month': '5', 'exp_year': str(NEXT_YEAR)})
        wallet = PaymentMethod.objects.get()
        assert (wallet.brand, wallet.exp_month, wallet.exp_year) == ('', None, None)
        assert str(wallet) == 'bKash •••• 5678'

    def test_is_expired(self, user):
        card = make_card(user, exp_month=3, exp_year=2026)
        assert card.is_expired(today=date(2026, 4, 1))
        assert not card.is_expired(today=date(2026, 3, 31))

    def test_make_default_and_delete(self, logged_in, user):
        first = make_card(user, '1111')
        second = make_card(user, '2222')
        logged_in.post(reverse('accounts:payment_method_default', args=[second.pk]))
        first.refresh_from_db()
        assert not first.is_default
        logged_in.post(reverse('accounts:payment_method_delete', args=[second.pk]))
        first.refresh_from_db()
        assert first.is_default

    @pytest.mark.parametrize('name,method', [
        ('accounts:payment_method_edit', 'get'),
        ('accounts:payment_method_edit', 'post'),
        ('accounts:payment_method_delete', 'post'),
        ('accounts:payment_method_default', 'post'),
    ])
    def test_another_users_method_is_a_404(self, logged_in, other_user, name, method):
        theirs = make_card(other_user)
        response = getattr(logged_in, method)(reverse(name, args=[theirs.pk]), CARD_POST)
        assert response.status_code == 404
        assert PaymentMethod.objects.filter(pk=theirs.pk).exists()


# --------------------------------------------------------------------- wishlist

class TestWishlist:
    def test_add_and_remove(self, logged_in, user, product):
        logged_in.post(reverse('accounts:wishlist_add', args=[product.id]))
        assert WishlistItem.objects.filter(user=user, product=product).exists()
        logged_in.post(reverse('accounts:wishlist_remove', args=[product.id]))
        assert not WishlistItem.objects.exists()

    def test_adding_twice_keeps_one_row(self, logged_in, product):
        url = reverse('accounts:wishlist_add', args=[product.id])
        logged_in.post(url)
        logged_in.post(url)
        assert WishlistItem.objects.count() == 1

    def test_add_requires_post(self, logged_in, product):
        assert logged_in.get(reverse('accounts:wishlist_add', args=[product.id])).status_code == 405

    def test_anonymous_add_goes_to_login(self, client, product):
        response = client.post(reverse('accounts:wishlist_add', args=[product.id]))
        assert response.status_code == 302
        assert response.url.startswith(reverse('accounts:login'))
        assert not WishlistItem.objects.exists()

    def test_unavailable_product_cannot_be_added(self, logged_in, make_product):
        hidden = make_product('hidden', status=False)
        response = logged_in.post(reverse('accounts:wishlist_add', args=[hidden.id]))
        assert response.status_code == 404

    def test_returns_to_a_safe_next(self, logged_in, product):
        response = logged_in.post(reverse('accounts:wishlist_add', args=[product.id]),
                                  {'next': product.get_absolute_url()})
        assert response.url == product.get_absolute_url()

    def test_ignores_an_offsite_next(self, logged_in, product):
        response = logged_in.post(reverse('accounts:wishlist_add', args=[product.id]),
                                  {'next': 'https://evil.example/'})
        assert response.url == reverse('accounts:wishlist')

    def test_page_lists_only_my_items(self, logged_in, user, other_user, product, make_product):
        other = make_product('other-thing')
        WishlistItem.objects.create(user=user, product=product)
        WishlistItem.objects.create(user=other_user, product=other)
        response = logged_in.get(reverse('accounts:wishlist'))
        assert [i.product for i in response.context['items']] == [product]

    def test_product_page_button_reflects_the_wishlist(self, logged_in, user, product):
        url = product.get_absolute_url()
        assert reverse('accounts:wishlist_add', args=[product.id]).encode() in logged_in.get(url).content
        WishlistItem.objects.create(user=user, product=product)
        assert reverse('accounts:wishlist_remove', args=[product.id]).encode() in logged_in.get(url).content

    def test_product_page_invites_visitors_to_log_in(self, client, product):
        response = client.get(product.get_absolute_url())
        assert response.status_code == 200
        assert b'to save it to your wishlist' in response.content


# --------------------------------------------------------------------- reviews

class TestMyReviews:
    @pytest.fixture
    def review(self, user, product):
        return Review.objects.create(product=product, user=user, rating=4, comment='Good.')

    def test_lists_only_my_reviews(self, logged_in, review, other_user, product):
        Review.objects.create(product=product, user=other_user, rating=1, comment='Bad.')
        response = logged_in.get(reverse('accounts:reviews'))
        assert list(response.context['reviews']) == [review]

    def test_edit(self, logged_in, review):
        response = logged_in.post(reverse('accounts:review_edit', args=[review.pk]),
                                  {'rating': '2', 'comment': 'Changed my mind.'})
        assert response.status_code == 302
        review.refresh_from_db()
        assert (review.rating, review.comment) == (2, 'Changed my mind.')

    def test_delete(self, logged_in, review):
        logged_in.post(reverse('accounts:review_delete', args=[review.pk]))
        assert not Review.objects.exists()

    def test_cannot_touch_another_users_review(self, logged_in, other_user, product):
        theirs = Review.objects.create(product=product, user=other_user, rating=5, comment='Mine.')
        assert logged_in.get(reverse('accounts:review_edit', args=[theirs.pk])).status_code == 404
        assert logged_in.post(reverse('accounts:review_delete', args=[theirs.pk])).status_code == 404
        assert Review.objects.filter(pk=theirs.pk).exists()


# --------------------------------------------------------------------- demo data

class TestSeedDemo:
    @pytest.fixture(autouse=True)
    def on_a_development_machine(self, settings):
        settings.DEBUG = True   # with it off, seed_demo refuses: see shop/test_seed_demo_safety.py

    def test_gives_the_demo_customer_a_full_account(self, db):
        call_command('seed_demo', stdout=io.StringIO())
        customer = User.objects.get(email='customer@example.com')
        assert customer.addresses.filter(is_default=True).count() == 1
        assert customer.payment_methods.count() == 2
        assert customer.wishlist_items.count() == 2
        assert customer.reviews.count() == 1

    def test_is_still_idempotent(self, db):
        call_command('seed_demo', stdout=io.StringIO())
        call_command('seed_demo', stdout=io.StringIO())
        customer = User.objects.get(email='customer@example.com')
        assert customer.addresses.count() == 1
        assert customer.payment_methods.count() == 2
        assert customer.wishlist_items.count() == 2
        assert customer.reviews.count() == 1

    def test_draws_an_image_for_every_demo_product(self, db, media_root):
        call_command('seed_demo', stdout=io.StringIO())
        from PIL import Image

        from shop.models import Product
        products = Product.objects.all()
        assert products.count() == 6
        for product in products:
            assert product.image.name == f'products/demo/{product.slug}.png'
            with Image.open(media_root / product.image.name) as image:
                assert image.size == (800, 800)

    def test_resets_demo_products_it_finds(self, db):
        call_command('seed_demo', stdout=io.StringIO())
        from shop.models import Product
        Product.objects.filter(slug='copper-kettle').update(price=1, status=False)

        call_command('seed_demo', stdout=io.StringIO())

        kettle = Product.objects.get(slug='copper-kettle')
        assert kettle.status and kettle.price > 1
