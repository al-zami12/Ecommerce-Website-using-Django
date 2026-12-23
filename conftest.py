from decimal import Decimal

import pytest
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory

from accounts.models import User
from shop.models import Category, Product

PASSWORD = 'sturdy-test-passphrase-42'


@pytest.fixture(autouse=True)
def clear_cache():
    """The sitemap is cached; never let one test's copy leak into the next."""
    from django.core.cache import cache
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def quick_password_hashing(settings):
    """Real hashing is slow on purpose, which made the suite spend most of its time on it. Tests only."""
    settings.PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    """Tests run with DEBUG off but never run collectstatic, so skip the hashed-name manifest."""
    settings.STORAGES = {**settings.STORAGES, 'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}}


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    """Uploads, thumbnails and demo images written by tests go to a temp folder."""
    settings.MEDIA_ROOT = tmp_path / 'media'
    return settings.MEDIA_ROOT


@pytest.fixture
def password():
    return PASSWORD


@pytest.fixture
def user(db):
    return User.objects.create_user('buyer@example.com', 'Buyer One', '0000000001', PASSWORD, email_confirmed=True)


@pytest.fixture
def other_user(db):
    return User.objects.create_user('other@example.com', 'Buyer Two', '0000000002', PASSWORD, email_confirmed=True)


@pytest.fixture
def admin_user_account(db):
    return User.objects.create_superuser('boss@example.com', 'The Boss', '0000000003', PASSWORD)


@pytest.fixture
def category(db):
    return Category.objects.create(name='Widgets', slug='widgets')


@pytest.fixture
def product(db, category):
    product = Product.objects.create(
        name='Test Widget',
        slug='test-widget',
        description='A widget, for testing.',
        price=Decimal('19.99'),
        stock=50,
        image='products/test-widget.png',
    )
    product.category.set([category])
    return product


@pytest.fixture
def make_product(db):
    def _make(slug, price='10.00', **kwargs):
        return Product.objects.create(
            name=kwargs.pop('name', slug.replace('-', ' ').title()),
            slug=slug,
            description=kwargs.pop('description', 'Description.'),
            price=Decimal(price),
            image=kwargs.pop('image', f'products/{slug}.png'),
            stock=kwargs.pop('stock', 50),
            **kwargs,
        )
    return _make


@pytest.fixture
def session_request():
    """A request object carrying a real session, for exercising Cart directly."""
    def _make(path='/'):
        request = RequestFactory().get(path)
        middleware = SessionMiddleware(lambda r: None)
        middleware.process_request(request)
        request.session.save()
        return request
    return _make
