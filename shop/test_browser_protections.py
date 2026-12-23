"""Headers that tell the browser what a page may do, and pages that obey them."""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse

from django_online_shop.middleware import BrowserProtectionMiddleware

TEMPLATES = [path for path in Path(settings.BASE_DIR).glob('**/templates/**/*.html') if '.venv' not in path.parts]
NOT_ALLOWED = {
    'a <style> block': r'<style',
    'a style attribute': r'\sstyle\s*=',
    'an inline script': r'<script(?![^>]*\ssrc=)',
    'an inline event handler': r'\son[a-z]+\s*=\s*["\']',
}


def policy(response):
    parts = (part.split() for part in response.headers['Content-Security-Policy'].split(';'))
    return {name: sources for name, *sources in parts}


@pytest.mark.django_db
class TestContentSecurityPolicy:
    def test_injected_scripts_would_not_run(self, client):
        rules = policy(client.get(reverse('shop:home')))

        assert "'unsafe-inline'" not in rules['script-src'] + rules['style-src']
        assert "'unsafe-eval'" not in rules['script-src']
        assert rules['object-src'] == rules['base-uri'] == rules['frame-ancestors'] == ["'none'"]

    def test_only_exact_files_are_allowed_from_other_sites(self, client):
        """A whole CDN would let an attacker load any package on it."""
        rules = policy(client.get(reverse('shop:home')))

        for source in rules['script-src'] + rules['style-src']:
            assert source == "'self'" or re.search(r'\.min\.(js|css)$', source), source

    def test_every_outside_file_the_pages_use_is_allowed(self, client):
        response = client.get(reverse('shop:home'))
        used = re.findall(r'<(?:script|link)[^>]*(?:src|href)="(https://[^"]+\.(?:js|css))"', response.content.decode())

        assert len(used) == 3
        assert set(used) <= set(policy(response)['script-src'] + policy(response)['style-src'])

    def test_checkout_may_go_on_to_sslcommerz(self, client):
        """Chrome applies form-action to the redirect that follows a form, which is how payment starts."""
        assert policy(client.get(reverse('shop:home')))['form-action'] == ["'self'", 'https://*.sslcommerz.com']

    def test_the_admin_is_covered_too(self, client):
        assert 'Content-Security-Policy' in client.get(reverse('admin:login')).headers

    @pytest.mark.parametrize('what', NOT_ALLOWED)
    def test_no_template_needs_what_the_policy_forbids(self, what):
        assert len(TEMPLATES) > 20
        found = [path.name for path in TEMPLATES if re.search(NOT_ALLOWED[what], path.read_text(encoding='utf-8'))]

        assert found == [], f'{what} in {found} would be blocked by the browser: use shop.css or shop.js'

    def test_djangos_own_debug_page_still_works(self, rf, settings):
        """It is built from inline styles and scripts, and only ever shown with DEBUG on."""
        middleware = BrowserProtectionMiddleware(lambda request: HttpResponse(status=500))

        settings.DEBUG = True
        assert 'Content-Security-Policy' not in middleware(rf.get('/')).headers
        settings.DEBUG = False
        assert 'Content-Security-Policy' in middleware(rf.get('/')).headers


@pytest.mark.django_db
class TestOtherHeaders:
    def test_pages_cannot_use_the_camera_microphone_or_location(self, client):
        header = client.get(reverse('shop:home')).headers['Permissions-Policy']

        assert all(f'{feature}=()' in header for feature in ('camera', 'microphone', 'geolocation'))

    @pytest.mark.parametrize('name', ['accounts:overview', 'accounts:addresses', 'accounts:orders', 'cart:detail'])
    def test_personal_pages_are_not_stored(self, client, user, name):
        """On a shared computer, the back button must not show the last customer's details."""
        client.force_login(user)

        assert 'no-store' in client.get(reverse(name)).headers['Cache-Control']

    def test_public_pages_may_be(self, client, product):
        assert 'no-store' not in client.get(product.get_absolute_url()).headers.get('Cache-Control', '')
