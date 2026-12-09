"""Konfigurasi Django untuk lingkungan production."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401, F403
from .base import SECRET_KEY as BASE_SECRET_KEY
from .base import get_env_bool, get_env_list

if not BASE_SECRET_KEY:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY wajib diatur pada environment variable untuk production."
    )

SECRET_KEY = BASE_SECRET_KEY

DEBUG = False

ALLOWED_HOSTS = get_env_list("DJANGO_ALLOWED_HOSTS")
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured(
        "DJANGO_ALLOWED_HOSTS wajib diisi pada environment variable untuk production."
    )

CSRF_TRUSTED_ORIGINS = get_env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# Keamanan HTTPS & Cookie untuk production
SECURE_SSL_REDIRECT = get_env_bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
