"""Base Django settings for MES.

Loaded first, then overridden by environment-specific settings (dev/prod/test).

See `docs/02_ARCHITECTURE.md` and `docs/07_DEVELOPMENT_WORKFLOW.md` for conventions.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]


# ============================================================================
# Environment helpers
# ============================================================================


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    value = env(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    value = env(name, default) or ""
    return [item.strip() for item in value.split(",") if item.strip()]


# ============================================================================
# Security / environment
# ============================================================================

SECRET_KEY = env("DJANGO_SECRET_KEY") or "unsafe-secret-key-for-dev-only"
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,backend,testserver")

CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "")
CORS_ALLOWED_ORIGINS = env_list(
    "DJANGO_CORS_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
)
CORS_ALLOW_CREDENTIALS = True

# Session & CSRF cookies
CSRF_COOKIE_HTTPONLY = False  # JS reads for X-CSRFToken header
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = env_bool("SESSION_COOKIE_SECURE", not DEBUG)
CSRF_COOKIE_SECURE = env_bool("CSRF_COOKIE_SECURE", not DEBUG)
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # 2 weeks (Django default)

# Fail fast in production if critical settings are missing
if not DEBUG:
    assert SECRET_KEY != "unsafe-secret-key-for-dev-only", (
        "DJANGO_SECRET_KEY must be set in production"
    )
    assert ALLOWED_HOSTS != ["localhost", "127.0.0.1", "backend", "testserver"], (
        "DJANGO_ALLOWED_HOSTS must be explicitly set in production"
    )

# Never use ATOMIC_REQUESTS — we use explicit @transaction.atomic on services
DATABASE_ATOMIC_REQUESTS = False


# ============================================================================
# Installed apps
# ============================================================================

INSTALLED_APPS = [
    # Third-party admin (first for template override)
    "unfold",
    "unfold.contrib.filters",
    # Django
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    # Third-party
    "corsheaders",
    "simple_history",
    # Project apps
    "apps.core",
    "apps.bom",
    "apps.catalog",
    "apps.inventory",
    "apps.deficits",
    "apps.workorders",
    "apps.warehouse",
    "apps.reports",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # simple_history: sets history_user on save() from request.user
    "simple_history.middleware.HistoryRequestMiddleware",
    # django-ratelimit: converts Ratelimited exception via RATELIMIT_VIEW
    "django_ratelimit.middleware.RatelimitMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


# ============================================================================
# Database
# ============================================================================

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "mes"),
        "USER": env("POSTGRES_USER", "mes"),
        "PASSWORD": env("POSTGRES_PASSWORD", "mes"),
        "HOST": env("POSTGRES_HOST", "db"),
        "PORT": env("POSTGRES_PORT", "5432"),
    }
}


# ============================================================================
# Authentication
# ============================================================================

AUTH_USER_MODEL = "core.User"

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
]

# Argon2 for password hashing (more secure than default PBKDF2)
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# ============================================================================
# Internationalization / Time
# ============================================================================

LANGUAGE_CODE = "uk"
LANGUAGES = [
    ("uk", "Українська"),
]

# Backend stores UTC; display in Europe/Kyiv via TIME_ZONE setting
# Template {{ value|date:... }} and Ninja responses serialize in TIME_ZONE
TIME_ZONE = "Europe/Kyiv"
USE_I18N = True
USE_TZ = True


# ============================================================================
# Static / Media
# ============================================================================

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = env("MEDIA_ROOT") or str(BASE_DIR / "media")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ============================================================================
# Unfold admin config
# ============================================================================

UNFOLD = {
    "SITE_TITLE": "MES — Виробнича система",
    "SITE_HEADER": "Виробнича система",
    "SITE_SYMBOL": "precision_manufacturing",
    "SHOW_HISTORY": True,
    "SHOW_VIEW_ON_SITE": False,
    "SIDEBAR": {
        "show_search": True,
        "navigation": [
            {
                "title": "Довідники",
                "icon": "menu_book",
                "items": [
                    {
                        "title": "Проєкти",
                        "link": "/admin/bom/project/",
                        "icon": "folder_managed",
                    },
                    {
                        "title": "Матеріали",
                        "link": "/admin/catalog/material/",
                        "icon": "layers",
                    },
                    {
                        "title": "Деталі",
                        "link": "/admin/bom/part/",
                        "icon": "hardware",
                    },
                    {
                        "title": "Вузли",
                        "link": "/admin/bom/assembly/",
                        "icon": "hub",
                    },
                    {
                        "title": "Компоненти вузлів",
                        "link": "/admin/bom/assemblycomponent/",
                        "icon": "device_hub",
                    },
                    {
                        "title": "Одиниці виміру",
                        "link": "/admin/bom/unitofmeasure/",
                        "icon": "straighten",
                    },
                    {
                        "title": "Групи номенклатури",
                        "link": "/admin/bom/nomenclaturegroup/",
                        "icon": "account_tree",
                    },
                    {
                        "title": "Креслення",
                        "link": "/admin/bom/projectdrawingfile/",
                        "icon": "draw",
                    },
                    {
                        "title": "Аркуші креслень",
                        "link": "/admin/bom/drawingsheet/",
                        "icon": "description",
                    },
                    {
                        "title": "Операції",
                        "link": "/admin/workorders/operation/",
                        "icon": "build",
                    },
                    {
                        "title": "Посади",
                        "link": "/admin/core/position/",
                        "icon": "badge",
                    },
                    {
                        "title": "Склади",
                        "link": "/admin/warehouse/warehouse/",
                        "icon": "warehouse",
                    },
                ],
            },
            {
                "title": "Документи",
                "icon": "description",
                "items": [
                    {
                        "title": "Прибуткові накладні",
                        "link": "/admin/inventory/stockreceipt/",
                        "icon": "receipt_long",
                    },
                    {
                        "title": "Рядки приймання",
                        "link": "/admin/inventory/stockreceiptline/",
                        "icon": "playlist_add_check",
                    },
                    {
                        "title": "Наряди",
                        "link": "/admin/workorders/workorder/",
                        "icon": "assignment",
                    },
                    {
                        "title": "Видача в цех",
                        "link": "/admin/workorders/materialissuenote/",
                        "icon": "local_shipping",
                    },
                    {
                        "title": "Прийоми з цеху",
                        "link": "/admin/warehouse/goodsreceipt/",
                        "icon": "move_to_inbox",
                    },
                    {
                        "title": "Звіти виробництва",
                        "link": "/admin/workorders/productionreport/",
                        "icon": "summarize",
                    },
                    {
                        "title": "Журнал документів",
                        "link": "/admin/documents-journal/",
                        "icon": "list_alt",
                    },
                ],
            },
            {
                "title": "Рядки нарядів",
                "icon": "view_list",
                "items": [
                    {
                        "title": "Завдання",
                        "link": "/admin/workorders/workordertaskline/",
                        "icon": "task_alt",
                    },
                    {
                        "title": "Видача",
                        "link": "/admin/workorders/workorderissueline/",
                        "icon": "outbox",
                    },
                    {
                        "title": "Здача",
                        "link": "/admin/workorders/workorderoutputline/",
                        "icon": "inbox",
                    },
                    {
                        "title": "Розкрій (план)",
                        "link": "/admin/workorders/workordercutplanline/",
                        "icon": "content_cut",
                    },
                    {
                        "title": "Розкрій (розміщення)",
                        "link": "/admin/workorders/workordercutplanplacement/",
                        "icon": "grid_view",
                    },
                ],
            },
            {
                "title": "Регістри",
                "icon": "table_view",
                "items": [
                    {
                        "title": "Залишки сировини",
                        "link": "/admin/inventory/materialstocklot/",
                        "icon": "inventory",
                    },
                    {
                        "title": "Рештки сировини",
                        "link": "/admin/inventory/materialstockitem/",
                        "icon": "recycling",
                    },
                    {
                        "title": "Залишки деталей/вузлів",
                        "link": "/admin/inventory/stockitem/",
                        "icon": "inventory_2",
                    },
                ],
            },
            {
                "title": "Адміністрування",
                "icon": "settings",
                "items": [
                    {
                        "title": "Користувачі",
                        "link": "/admin/core/user/",
                        "icon": "person",
                    },
                    {
                        "title": "Лічильники номерів нарядів",
                        "link": "/admin/workorders/workordernumbersequence/",
                        "icon": "pin",
                    },
                    {
                        "title": "Лічильники номерів накладних",
                        "link": "/admin/inventory/stockreceiptnumbersequence/",
                        "icon": "pin",
                    },
                ],
            },
        ],
    },
}


# ============================================================================
# Simple History
# ============================================================================

SIMPLE_HISTORY_REVERT_DISABLED = False
SIMPLE_HISTORY_CLEANUP_BATCH_SIZE = 1000


# ============================================================================
# Logging
# ============================================================================

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": "pythonjsonlogger.json.JsonFormatter",
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
        },
        "console": {
            "format": "[{levelname}] {asctime} {name} | {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "console" if DEBUG else "json",
        }
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "django.db.backends": {"level": "WARNING"},  # suppress SQL unless DEBUG
    },
}


# ============================================================================
# File uploads
# ============================================================================

# Max PDF for drawings: 50MB
DATA_UPLOAD_MAX_MEMORY_SIZE = 52_428_800  # 50 MB
FILE_UPLOAD_MAX_MEMORY_SIZE = 52_428_800

# Drawing processing timeout (synchronous)
DRAWING_UPLOAD_TIMEOUT_SECONDS = 60


# ============================================================================
# Ratelimit
# ============================================================================

RATELIMIT_ENABLE = not DEBUG  # enabled in prod/stage, disabled in dev
RATELIMIT_VIEW = "apps.core.views.rate_limited"


# ============================================================================
# Project-specific
# ============================================================================

# WO numbering prefixes per type
WORK_ORDER_NUMBER_PREFIXES = {
    "cutter": "C",
    "welder": "W",
    "fitter": "F",
}

# StockReservation race protection: lock timeout in seconds
RESERVATION_LOCK_TIMEOUT_SECONDS = 5
