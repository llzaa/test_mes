"""Test settings. Used by pytest.

Uses PostgreSQL (same as production) for full compatibility with ArrayField
and other PostgreSQL-specific features. Disables ratelimit for tests.
"""

from .base import *  # noqa: F403

DEBUG = False

# Use PostgreSQL for tests to support ArrayField and other PG-specific fields.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "mes"),  # noqa: F405
        "USER": env("POSTGRES_USER", "mes"),  # noqa: F405
        "PASSWORD": env("POSTGRES_PASSWORD", "mes"),  # noqa: F405
        "HOST": env("POSTGRES_HOST", "db"),  # noqa: F405
        "PORT": env("POSTGRES_PORT", "5432"),  # noqa: F405
        "TEST": {
            "NAME": env("POSTGRES_TEST_DB", "test_mes"),  # noqa: F405
        },
    }
}

# Disable ratelimit in tests
RATELIMIT_ENABLE = False

# Faster password hashing for tests
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

# Disable migrations for faster test DB setup (optional — enable if tests become slow)
# class DisableMigrations:
#     def __contains__(self, item):
#         return True
#     def __getitem__(self, item):
#         return None
# MIGRATION_MODULES = DisableMigrations()

# Use in-memory cache for tests
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }
}

# Use temp media directory (cleaned up by pytest)
import tempfile  # noqa: E402

MEDIA_ROOT = tempfile.mkdtemp(prefix="mes_test_media_")
