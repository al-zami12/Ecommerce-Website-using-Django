"""Headers that limit what a page can do in the visitor's browser.

If an attacker ever got their own HTML onto a page, the Content-Security-Policy
is what would stop it from running a script, loading one from elsewhere, or
sending a form (a login, say) to another site.

The policy forbids inline <script>, <style>, style="..." and onclick="...". Put
those in shop/static/shop/shop.js and shop.css instead; a test checks this.
"""

from django.conf import settings
from django.utils.cache import patch_cache_control

BOOTSTRAP = 'https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist'
FONT_AWESOME = 'https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0'

# Exact files, not whole CDNs: those host every public package, an attacker's too.
# Change these together with the links in templates/base.html.
CONTENT_SECURITY_POLICY = {
    'default-src': ["'self'"],
    'script-src': ["'self'", f'{BOOTSTRAP}/js/bootstrap.bundle.min.js'],
    'style-src': ["'self'", f'{BOOTSTRAP}/css/bootstrap.min.css', f'{FONT_AWESOME}/css/all.min.css'],
    'font-src': ["'self'", f'{FONT_AWESOME}/webfonts/'],
    'img-src': ["'self'", 'data:'],   # data: is Bootstrap's own icons
    # Browsers apply this to redirects after a form too, and "Proceed to Payment"
    # is a form that ends on SSLCOMMERZ. Another gateway's address belongs here.
    'form-action': ["'self'", 'https://*.sslcommerz.com'],
    'frame-ancestors': ["'none'"],
    'base-uri': ["'none'"],
    'object-src': ["'none'"],
}
POLICY_HEADER = '; '.join(' '.join([name, *sources]) for name, sources in CONTENT_SECURITY_POLICY.items())
PERMISSIONS = 'camera=(), microphone=(), geolocation=(), payment=(), usb=()'

# Parts of the site that show one person's details.
PERSONAL = {'accounts', 'cart', 'orders'}


class BrowserProtectionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault('Permissions-Policy', PERMISSIONS)

        # Django's debug page is all inline styles, and is only shown with DEBUG on.
        debug_page = settings.DEBUG and response.status_code >= 400
        if response.get('Content-Type', '').startswith('text/html') and not debug_page:
            response.headers.setdefault('Content-Security-Policy', POLICY_HEADER)

        match = request.resolver_match
        if match and match.namespace in PERSONAL and 'Cache-Control' not in response:
            patch_cache_control(response, no_store=True, private=True)
        return response
