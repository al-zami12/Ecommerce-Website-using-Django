"""Static files are served by WhiteNoise once collected, with DEBUG off."""

from django.conf import settings


def test_whitenoise_sits_right_after_the_security_middleware():
    assert settings.MIDDLEWARE[:2] == ['django.middleware.security.SecurityMiddleware',
                                       'whitenoise.middleware.WhiteNoiseMiddleware']


def test_production_storage_hashes_and_compresses(monkeypatch):
    import importlib

    import django_online_shop.settings as shop_settings
    monkeypatch.setenv('DEBUG', 'False')
    try:
        reloaded = importlib.reload(shop_settings)
        assert reloaded.STORAGES['staticfiles']['BACKEND'] == 'whitenoise.storage.CompressedManifestStaticFilesStorage'
    finally:
        monkeypatch.delenv('DEBUG')
        importlib.reload(shop_settings)
