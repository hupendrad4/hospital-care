"""The provider's panel. It knows which hospitals exist and what each one has.

It is a separate program with its own data, and never holds anything about patients.
"""

import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from care_features.plan import new_key

BASE_DIR = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("PANEL_DATA", BASE_DIR / "data"))
DATA.mkdir(mode=0o700, parents=True, exist_ok=True)


def kept(name, make):
    """A secret made once, readable only by this program. Both belong in the backup."""
    path = DATA / name
    try:
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path.read_text().strip()
    value = make()
    with os.fdopen(handle, "w") as file:
        file.write(value)
    return value


SECRET_KEY = kept("secret.key", lambda: secrets.token_urlsafe(50))
# Hospitals trust only plans signed with this. Losing it means connecting them all again.
SIGNING_KEY = kept("signing.key", new_key)

# Where this panel is opened, and where hospitals reach it if that is another address.
ADDRESS = os.environ.get("PANEL_ADDRESS", "http://localhost:4300").rstrip("/")
HOSPITALS_USE = os.environ.get("PANEL_ADDRESS_FOR_HOSPITALS", ADDRESS).rstrip("/")
SAFE = ADDRESS.startswith("https://")
DEBUG = False
ALLOWED_HOSTS = [urlsplit(ADDRESS).hostname, urlsplit(HOSPITALS_USE).hostname]
CSRF_TRUSTED_ORIGINS = [ADDRESS]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if SAFE else None
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SAFE
SESSION_COOKIE_NAME, CSRF_COOKIE_NAME = "panel_session", "panel_csrf"
SESSION_COOKIE_AGE = 12 * 60 * 60
SECURE_HSTS_SECONDS = 31536000 if SAFE else 0
X_FRAME_OPTIONS = "DENY"
DATA_UPLOAD_MAX_MEMORY_SIZE = 100_000

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "hospitals",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "panel.urls"
WSGI_APPLICATION = "panel.wsgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA / "panel.sqlite3",
        "OPTIONS": {
            # One writer at a time, so two people cannot overwrite each other's change.
            "transaction_mode": "IMMEDIATE",
            "timeout": 20,
            "init_command": "PRAGMA journal_mode=WAL;",
        },
    }
}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
    )
]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "hospitals"
LOGOUT_REDIRECT_URL = "login"
LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True
STATIC_URL = "/static/"
WHITENOISE_USE_FINDERS = True
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
