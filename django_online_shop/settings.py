"""
Django settings for django_online_shop project.

Values that differ between machines (secret key, debug, hosts, database) are read
from the environment. A .env file in the project root is loaded if present; see
.env.example. The defaults below are development defaults, so `runserver` works
on a fresh clone with no .env at all. With DEBUG off the unsafe ones are refused
at the end of this file.
"""

from pathlib import Path

import environ

from django_online_shop.production import refuse_if_unsafe

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, True),
    SECRET_KEY=(str, 'django-insecure-dev-only-key-do-not-use-in-production'),
    ALLOWED_HOSTS=(list, ['localhost', '127.0.0.1', '[::1]']),
    DATABASE_URL=(str, f'sqlite:///{BASE_DIR / "db.sqlite3"}'),
    CURRENCY_CODE=(str, 'BDT'),
    CURRENCY_SYMBOL=(str, '৳'),
    PAYMENT_GATEWAY=(str, 'orders.gateways.FakeGateway'),
    DEFAULT_FROM_EMAIL=(str, 'Online Shop <noreply@localhost>'),
    LOG_LEVEL=(str, 'INFO'),
    SERVE_MEDIA=(bool, False),
    SSLCOMMERZ_STORE_ID=(str, ''),
    SSLCOMMERZ_STORE_PASSWORD=(str, ''),
    SSLCOMMERZ_SANDBOX=(bool, True),
    ALLOW_TEST_PAYMENTS=(bool, False),
)
environ.Env.read_env(BASE_DIR / '.env')

SECRET_KEY = env('SECRET_KEY')
DEBUG = env('DEBUG')
ALLOWED_HOSTS = env('ALLOWED_HOSTS')

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sitemaps',
    'accounts.apps.AccountsConfig',
    'shop.apps.ShopConfig',
    'cart.apps.CartConfig',
    'orders.apps.OrdersConfig',
    'sorl.thumbnail',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    # Serves collected static files (the admin's CSS and JS) with DEBUG off.
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django_online_shop.middleware.BrowserProtectionMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    # Picks the language: the visitor's choice (a cookie), else their browser's.
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'django_online_shop.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'django_online_shop.wsgi.application'

# Database
# https://docs.djangoproject.com/en/5.2/ref/settings/#databases

DATABASES = {
    'default': env.db(),
}

# Authentication
# https://docs.djangoproject.com/en/5.2/topics/auth/customizing/

AUTH_USER_MODEL = 'accounts.User'
AUTHENTICATION_BACKENDS = ['accounts.backends.ThrottledBackend']

# A reset link takes over an account, so it is good for an hour, not Django's three days.
PASSWORD_RESET_TIMEOUT = 60 * 60

LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'shop:home'
LOGOUT_REDIRECT_URL = 'shop:home'

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
# https://docs.djangoproject.com/en/5.2/topics/i18n/

LANGUAGE_CODE = 'en'

# The languages a visitor can switch between (footer). Translations of the
# shop's own text live in locale/<code>/LC_MESSAGES/django.po; after editing
# one, run `python manage.py compilemessages` (needs GNU gettext).
LANGUAGES = [
    ('en', 'English'),
    ('bn', 'বাংলা'),
]
LOCALE_PATHS = [BASE_DIR / 'locale']

# Dates on pages, in emails and on the sales dashboard are shown in this zone;
# the database still stores UTC.
TIME_ZONE = env('TIME_ZONE', default='Asia/Dhaka')

USE_I18N = True

USE_TZ = True

# Static and media files
# https://docs.djangoproject.com/en/5.2/howto/static-files/

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# With DEBUG off nothing else serves static files, so WhiteNoise does: run
# `python manage.py collectstatic` once per deploy. Files get a content hash in
# their name and are compressed, so browsers can cache them for a year.
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {
        'BACKEND': ('django.contrib.staticfiles.storage.StaticFilesStorage' if DEBUG
                    else 'whitenoise.storage.CompressedManifestStaticFilesStorage'),
    },
}

MEDIA_URL = '/media/'
MEDIA_ROOT = env.path('MEDIA_ROOT', default=BASE_DIR / 'media')
# See django_online_shop/urls.py: lets Django serve uploads with DEBUG off.
SERVE_MEDIA = env('SERVE_MEDIA')

# Email
# EMAIL_URL picks the backend and server in one value. The default prints every
# email to the runserver console, so password resets work with no mail server.
#   smtp+tls://user:password@smtp.example.com:587

EMAIL_CONFIG = env.email_url('EMAIL_URL', default='consolemail://')
vars().update(EMAIL_CONFIG)
DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL')
SERVER_EMAIL = DEFAULT_FROM_EMAIL

# New customers open a link sent to their email address before their first
# order, so accounts cannot be made with addresses that are not theirs.
REQUIRE_CONFIRMED_EMAIL = env.bool('REQUIRE_CONFIRMED_EMAIL', default=True)

# Currency
# One currency for the whole shop: CURRENCY_SYMBOL is what templates show (through
# the `money` filter) and CURRENCY_CODE is what the payment gateway charges in.

CURRENCY_CODE = env('CURRENCY_CODE')
CURRENCY_SYMBOL = env('CURRENCY_SYMBOL')

# Payments
# Dotted path to the PaymentGateway implementation used at checkout. The default
# is a local fake gateway; a real provider implements the same two methods.

PAYMENT_GATEWAY = env('PAYMENT_GATEWAY')

# How long an unpaid order may hold its stock before it is cancelled.
UNPAID_ORDER_HOURS = env.int('UNPAID_ORDER_HOURS', default=2)

# Used only when PAYMENT_GATEWAY is orders.gateways.SslcommerzGateway.
SSLCOMMERZ_STORE_ID = env('SSLCOMMERZ_STORE_ID')
SSLCOMMERZ_STORE_PASSWORD = env('SSLCOMMERZ_STORE_PASSWORD')
SSLCOMMERZ_SANDBOX = env('SSLCOMMERZ_SANDBOX')

# With DEBUG off, the pretend gateway and the SSLCOMMERZ sandbox are refused,
# because both give goods away. A demo or staging site can opt in with this.
ALLOW_TEST_PAYMENTS = env('ALLOW_TEST_PAYMENTS')

# Logging
# Everything goes to the console (stderr), which is what runserver, gunicorn,
# Docker and most hosts collect. Payment events are logged by orders.services
# and orders.views at INFO, problems at WARNING.

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'plain': {'format': '{asctime} {levelname} {name}: {message}', 'style': '{'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'plain'},
    },
    'root': {'handlers': ['console'], 'level': 'WARNING'},
    'loggers': {
        'orders': {'handlers': ['console'], 'level': env('LOG_LEVEL'), 'propagate': False},
        'accounts': {'handlers': ['console'], 'level': env('LOG_LEVEL'), 'propagate': False},
        'django': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
    },
}

# Default primary key field type
# https://docs.djangoproject.com/en/5.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Security settings that only make sense once DEBUG is off. Kept here so a
# production deployment gets them by flipping a single environment variable.

# SECURE_SSL (default: on whenever DEBUG is off) turns on the HTTPS-only
# settings. Turn it off only to try a DEBUG-off build over plain http on your
# own machine, as docker-compose.yml does.
SECURE_SSL = env.bool('SECURE_SSL', default=not DEBUG)

# Hosts that end HTTPS at a proxy (Render, Railway, nginx...) forward plain
# http and say so in X-Forwarded-Proto; trust that header only behind one.
BEHIND_HTTPS_PROXY = env.bool('BEHIND_HTTPS_PROXY', default=False)
if BEHIND_HTTPS_PROXY:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# The header in which that proxy passes on the visitor's address, which the
# login limits count by (accounts/client_ip.py). It must be one your host sets.
CLIENT_IP_HEADER = env.str('CLIENT_IP_HEADER', default='X-Forwarded-For' if BEHIND_HTTPS_PROXY else '')

# Full origins allowed to POST forms, e.g. https://shop.example.com
CSRF_TRUSTED_ORIGINS = env.list('CSRF_TRUSTED_ORIGINS', default=[])

if SECURE_SSL:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

if not DEBUG:
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = 'DENY'

    refuse_if_unsafe(
        secret_key=SECRET_KEY,
        allowed_hosts=ALLOWED_HOSTS,
        payment_gateway=PAYMENT_GATEWAY,
        store_id=SSLCOMMERZ_STORE_ID,
        store_password=SSLCOMMERZ_STORE_PASSWORD,
        sandbox=SSLCOMMERZ_SANDBOX,
        allow_test_payments=ALLOW_TEST_PAYMENTS,
        email_chosen='EMAIL_URL' in env,
    )
