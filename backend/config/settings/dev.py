from .base import *  # noqa: F403

DEBUG = True
ALLOWED_HOSTS = ["*"]
CORS_ALLOW_ALL_ORIGINS = True
# Trust all local dev origins — Vite proxy (5173), direct backend (8000), CI variations.
# Django requires explicit origins; wildcard "http://*" is not supported.
CSRF_TRUSTED_ORIGINS = [
    "http://localhost:5173",
    "http://localhost:8000",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:8000",
    # Cloudflared dev tunnels (random hostnames per restart).
    "https://*.trycloudflare.com",
]
