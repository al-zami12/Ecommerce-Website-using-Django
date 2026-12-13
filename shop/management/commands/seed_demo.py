"""Populate the database with enough data to click through the shop.

Idempotent: every row is looked up by a natural key first, so running it twice
changes nothing. Product images reuse whatever is already in MEDIA_ROOT/products,
falling back to a generated placeholder if that directory is empty.
"""

from datetime import timedelta
from decimal import Decimal
from itertools import cycle

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Address, PaymentMethod, User, WishlistItem
from orders.models import Coupon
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

DEMO_PASSWORD = 'demo-pass-4321'


class Command(BaseCommand):
    help = 'Create demo categories, products, users and a coupon.'

    def handle(self, *args, **options):
        with transaction.atomic():
            subcategories = self._create_categories()
            self._create_products(subcategories)
            self._create_users()
            self._create_coupon()
            self._fill_customer_account()

        self.stdout.write(self.style.SUCCESS('Demo data ready.'))
        self.stdout.write(f'  admin:    admin@example.com / {DEMO_PASSWORD}')
        self.stdout.write(f'  customer: customer@example.com / {DEMO_PASSWORD}')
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
        images = cycle(self._available_images())
        for name, category_slug, price, description in PRODUCTS:
            product, created = Product.objects.get_or_create(
                slug=self._slug(name),
                defaults={
                    'name': name,
                    'description': description,
                    'price': Decimal(price),
                    'status': True,
                    'image': next(images),
                },
            )
            if created:
                product.category.set([subcategories[category_slug]])

    def _create_users(self):
        if not User.objects.filter(email='admin@example.com').exists():
            User.objects.create_superuser(
                email='admin@example.com',
                full_name='Demo Admin',
                phone_number='0000000000',
                password=DEMO_PASSWORD,
            )
        if not User.objects.filter(email='customer@example.com').exists():
            User.objects.create_user(
                email='customer@example.com',
                full_name='Demo Customer',
                phone_number='0000000001',
                password=DEMO_PASSWORD,
            )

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

    def _available_images(self):
        """Paths relative to MEDIA_ROOT, as ImageField stores them."""
        products_dir = settings.MEDIA_ROOT / 'products'
        paths = sorted(
            path.relative_to(settings.MEDIA_ROOT).as_posix()
            for path in products_dir.rglob('*')
            if path.is_file() and path.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp'}
        ) if products_dir.exists() else []

        return paths or [self._make_placeholder()]

    def _make_placeholder(self):
        from PIL import Image

        relative = 'products/placeholder.png'
        target = settings.MEDIA_ROOT / relative
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            Image.new('RGB', (600, 600), (222, 226, 230)).save(target)
        return relative

    @staticmethod
    def _slug(name):
        from django.utils.text import slugify

        return slugify(name)
