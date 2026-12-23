"""Static files are served by WhiteNoise once collected, with DEBUG off."""

from django.conf import settings


def test_whitenoise_sits_right_after_the_security_middleware():
    assert settings.MIDDLEWARE[:2] == ['django.middleware.security.SecurityMiddleware',
                                       'whitenoise.middleware.WhiteNoiseMiddleware']


def test_production_storage_hashes_and_compresses(monkeypatch):
    import importlib

    import django_online_shop.settings as shop_settings
    try:
        with monkeypatch.context() as production:
            production.setenv('DEBUG', 'False')
            production.setenv('SECRET_KEY', 'long-enough-to-start-with-debug-off')
            production.setenv('ALLOW_TEST_PAYMENTS', 'True')
            production.setenv('EMAIL_URL', 'consolemail://')
            reloaded = importlib.reload(shop_settings)
            backend = reloaded.STORAGES['staticfiles']['BACKEND']
        assert backend == 'whitenoise.storage.CompressedManifestStaticFilesStorage'
    finally:
        importlib.reload(shop_settings)
