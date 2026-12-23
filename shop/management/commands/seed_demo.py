"""Populate the database with enough data to click through the shop.

Idempotent: every row is looked up by a natural key first, so running it twice
changes nothing. The six demo products are reset to the values below each time,
and their images are drawn by shop.demo_images rather than stored in git.

It is meant for your own machine. DEMO_PASSWORD is public, so with DEBUG off the
command refuses to run; --force overrides that and makes up new passwords.
"""

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import get_random_string

from accounts.models import Address, PaymentMethod, User, WishlistItem
from orders.models import Coupon
from shop.demo_images import ensure_product_image
from shop.models import Category, Product, Review

CATEGORIES = [
    ('Electronics', ['Laptops', 'Phones']),
    ('Home', ['Kitchen', 'Furniture']),
]

# Prices are in the shop's currency, taka by default (settings.CURRENCY_CODE).
PRODUCTS = [
    ('Aurora 14 Laptop', 'laptops', '124900.00', 'A 14-inch ultrabook with a 12-hour battery and a matte display.'),
    ('Vector Pro 16', 'laptops', '219500.00', 'Sixteen inches of workstation, built for compiling and rendering.'),
    ('Pixel Line 7', 'phones', '74999.00', 'Compact phone with a camera that behaves well in poor light.'),
    ('Signal Mini', 'phones', '18500.00', 'A small, cheap, stubbornly long-lasting handset.'),
    ('Copper Kettle', 'kitchen', '3450.00', 'Stovetop kettle in hammered copper. Whistles, eventually.'),
    ('Oak Reading Chair', 'furniture', '38900.00', 'Solid oak frame with a wool seat, made to be sat in for hours.'),
]

# Units on hand per product, in PRODUCTS order: one sold out, one nearly.
DEMO_STOCK = [12, 3, 25, 0, 40, 8]

DEMO_PASSWORD = 'demo-pass-4321'   # also in README.md


class Command(BaseCommand):
    help = 'Create demo categories, products, users and a coupon.'

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true',
                            help='Run even with DEBUG off, giving new accounts random passwords.')

    def handle(self, *args, force=False, **options):
        if not settings.DEBUG and not force:
            raise CommandError('DEBUG is off, so this may be a live shop. seed_demo adds demo products, a coupon and '
                               'an admin account. If that is really what you want, run it again with --force.')
        with transaction.atomic():
            subcategories = self._create_categories()
            self._create_products(subcategories)
            admin_password, customer_password = self._create_users()
            self._create_coupon()
            self._fill_customer_account()

        self.stdout.write(self.style.SUCCESS('Demo data ready.'))
        self.stdout.write(f'  admin:    admin@example.com / {admin_password}')
        self.stdout.write(f'  customer: customer@example.com / {customer_password}')
        self.stdout.write('  coupon:   WELCOME10 (10% off)')

    def _create_categories(self):
        subcategories = {}
        for parent_name, child_names in CATEGORIES:
            parent, _ = Category.objects.get_or_create(
                slug=self._slug(parent_name),
                defaults={'name': parent_name, 'is_sub': False},
            )
            for child_name in child_names:
                child, _ = Category.objects.get_or_create(
                    slug=self._slug(child_name),
                    defaults={'name': child_name, 'is_sub': True, 'sub_category': parent},
                )
                subcategories[child.slug] = child
        return subcategories

    def _create_products(self, subcategories):
        for (name, category_slug, price, description), stock in zip(PRODUCTS, DEMO_STOCK, strict=True):
            slug = self._slug(name)
            product, _ = Product.objects.update_or_create(
                slug=slug,
                defaults={
                    'name': name,
                    'description': description,
                    'price': Decimal(price),
                    'status': True,
                    'stock': stock,
                    'image': ensure_product_image(slug, name, category_slug),
                },
            )
            product.category.set([subcategories[category_slug]])

    def _create_users(self):
        """Create the two accounts if they are missing. Returns the passwords to print."""
        return (
            self._create_user(User.objects.create_superuser, 'admin@example.com', 'Demo Admin', '0000000000'),
            self._create_user(User.objects.create_user, 'customer@example.com', 'Demo Customer', '0000000001',
                              email_confirmed=True),
        )

    @staticmethod
    def _create_user(create, email, full_name, phone_number, **extra):
        if User.objects.filter(email=email).exists():
            return '(unchanged)'
        password = DEMO_PASSWORD if settings.DEBUG else get_random_string(20)
        create(email=email, full_name=full_name, phone_number=phone_number, password=password, **extra)
        return password

    def _fill_customer_account(self):
        """Give the demo customer something on every page of their account."""
        customer = User.objects.get(email='customer@example.com')
        Address.objects.get_or_create(
            user=customer, label='Home',
            defaults={
                'recipient_name': 'Demo Customer', 'phone_number': '01700000001',
                'line1': 'House 12, Road 5', 'line2': 'Dhanmondi', 'city': 'Dhaka',
                'postal_code': '1205', 'country': 'Bangladesh',
            },
        )
        PaymentMethod.objects.get_or_create(
            user=customer, kind=PaymentMethod.Kind.CARD, last4='4242',
            defaults={'brand': PaymentMethod.Brand.VISA, 'nickname': 'Everyday card',
                      'exp_month': 12, 'exp_year': timezone.now().year + 3},
        )
        PaymentMethod.objects.get_or_create(
            user=customer, kind=PaymentMethod.Kind.BKASH, last4='0001',
            defaults={'nickname': 'Personal bKash'},
        )
        for slug in ('vector-pro-16', 'oak-reading-chair'):
            WishlistItem.objects.get_or_create(user=customer, product=Product.objects.get(slug=slug))
        Review.objects.get_or_create(
            user=customer, product=Product.objects.get(slug='copper-kettle'),
            defaults={'rating': 4, 'comment': 'Heats up fast and looks great on the stove.'},
        )

    def _create_coupon(self):
        now = timezone.now()
        Coupon.objects.get_or_create(
            code='WELCOME10',
            defaults={
                'valid_from': now - timedelta(days=1),
                'valid_to': now + timedelta(days=365),
                'discount': 10,
                'status': True,
            },
        )

    @staticmethod
    def _slug(name):
        from django.utils.text import slugify

        return slugify(name)
