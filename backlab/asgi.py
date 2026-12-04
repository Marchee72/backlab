"""
ASGI config for backlab project.

It exposes the ASGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/asgi/
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backlab.settings')

# Bajo ASGI (uvicorn/daphne) producción es el default: DEBUG=1 tiene que ser explícito. runserver ya cargó settings.
os.environ.setdefault('DEBUG', '0')

application = get_asgi_application()
