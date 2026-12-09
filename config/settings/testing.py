"""Konfigurasi pengujian sementara menggunakan SQLite in-memory.

Gunakan file settings ini HANYA saat menjalankan test otomatis tanpa server MySQL aktif:
    python manage.py test --settings=config.settings.testing
"""

from .development import *  # noqa: F401, F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

# Gunakan hasher cepat khusus lingkungan pengujian otomatis untuk mempercepat eksekusi test.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
