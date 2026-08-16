"""Production settings. Loaded on VPS deployment.

Inherits from base.py. Overrides for hardened security.
"""

from .base import *  # noqa: F403

DEBUG = False

# Reverse proxy (Caddy) tells Django about original HTTPS
USE_X_FORWARDED_HOST = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Cookie security
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# HSTS (Caddy handles cert, but also tell browser)
SECURE_HSTS_SECONDS = 31536000  # 1 year
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# Content security
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"

# Session
SESSION_COOKIE_HTTPONLY = True
