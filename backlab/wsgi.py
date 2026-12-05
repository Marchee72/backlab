"""
WSGI config for backlab project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backlab.settings')

# Bajo WSGI (gunicorn) producción es el default: DEBUG=1 tiene que ser explícito. runserver ya cargó settings.
os.environ.setdefault('DEBUG', '0')

application = get_wsgi_application()
