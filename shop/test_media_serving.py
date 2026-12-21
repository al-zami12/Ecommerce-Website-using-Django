"""Uploaded images are served when DEBUG is on, or when SERVE_MEDIA says so."""

import importlib

import pytest
from django.urls import clear_url_caches

import django_online_shop.urls


@pytest.fixture
def reload_urls(settings):
    def _reload(**overrides):
        for name, value in overrides.items():
            setattr(settings, name, value)
        clear_url_caches()
        importlib.reload(django_online_shop.urls)
    yield _reload
    settings.DEBUG = False
    settings.SERVE_MEDIA = False
    clear_url_caches()
    importlib.reload(django_online_shop.urls)


@pytest.mark.django_db
class TestMediaServing:
    def test_served_with_serve_media(self, client, reload_urls, media_root):
        (media_root / 'products').mkdir(parents=True)
        (media_root / 'products' / 'photo.png').write_bytes(b'png-bytes')
        reload_urls(DEBUG=False, SERVE_MEDIA=True)

        response = client.get('/media/products/photo.png')

        assert response.status_code == 200
        assert b''.join(response.streaming_content) == b'png-bytes'

    def test_not_served_by_default_with_debug_off(self, client, reload_urls, media_root):
        (media_root / 'products').mkdir(parents=True)
        (media_root / 'products' / 'photo.png').write_bytes(b'png-bytes')
        reload_urls(DEBUG=False, SERVE_MEDIA=False)

        assert client.get('/media/products/photo.png').status_code == 404
