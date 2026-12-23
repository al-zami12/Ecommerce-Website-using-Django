"""
WSGI config for django_online_shop project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/3.2/howto/deployment/wsgi/
"""

import os

from django.conf import settings
from django.core.wsgi import get_wsgi_application

from django_online_shop.production import refuse_debug_on_a_real_server

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'django_online_shop.settings')

application = get_wsgi_application()

refuse_debug_on_a_real_server(settings.DEBUG)
