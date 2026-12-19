import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("MOMLENS_DATA_DIR", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DEBUG = os.environ.get("MOMLENS_DEBUG", "1") == "1"

SECRET_KEY = os.environ.get("MOMLENS_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set MOMLENS_SECRET_KEY when MOMLENS_DEBUG is not 1.")
    SECRET_KEY = "momlens-local-development-key"

ALLOWED_HOSTS = [
    host
    for host in os.environ.get("MOMLENS_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host
]

INSTALLED_APPS = [
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "minutes",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# Flash messages live in a cookie, so the app needs no session table.
MESSAGE_STORAGE = "django.contrib.messages.storage.cookie.CookieStorage"

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    }
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA_DIR / "momlens.sqlite3",
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True

STATIC_URL = "static/"
MEDIA_ROOT = DATA_DIR / "pdfs"

# MoMLens
CHROMA_DIR = DATA_DIR / "chroma"
EMBEDDING_MODEL = os.environ.get("MOMLENS_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
MAX_UPLOAD_MB = int(os.environ.get("MOMLENS_MAX_UPLOAD_MB", "50"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
SEARCH_RESULT_LIMIT = 10
SEARCH_MIN_SIMILARITY = float(os.environ.get("MOMLENS_MIN_SIMILARITY", "0.25"))
