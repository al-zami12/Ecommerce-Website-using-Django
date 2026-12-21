"""URL configuration for django_online_shop."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls', namespace='accounts')),
    path('cart/', include('cart.urls', namespace='cart')),
    path('orders/', include('orders.urls', namespace='orders')),
    path('', include('shop.urls', namespace='shop')),
]

# Uploaded product images. Django serves them itself while DEBUG is on. With
# DEBUG off, set SERVE_MEDIA=True to keep doing so on a small single-server
# deployment; behind nginx or with cloud storage, leave it off and let those
# serve MEDIA_ROOT instead.
if settings.DEBUG or settings.SERVE_MEDIA:
    media_prefix = settings.MEDIA_URL.lstrip('/')
    urlpatterns.insert(0, re_path(rf'^{media_prefix}(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}))
