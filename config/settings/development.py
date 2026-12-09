"""Konfigurasi Django untuk lingkungan development lokal."""

from django.core.management.utils import get_random_secret_key

from .base import *  # noqa: F401, F403
from .base import SECRET_KEY as BASE_SECRET_KEY
from .base import get_env_bool, get_env_list

# Gunakan key acak sementara hanya jika DJANGO_SECRET_KEY belum diatur di .env lokal
SECRET_KEY = BASE_SECRET_KEY or get_random_secret_key()

DEBUG = get_env_bool("DJANGO_DEBUG", default=True)

ALLOWED_HOSTS = get_env_list(
    "DJANGO_ALLOWED_HOSTS",
    default=["127.0.0.1", "localhost"],
)
