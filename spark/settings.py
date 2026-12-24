import json
import os
import secrets
import sys
import tempfile
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("SPARK_DATA_DIR", BASE_DIR / "data"))
DEBUG = os.environ.get("SPARK_DEBUG", "1") == "1"
try:
    SPARK_API_TOKEN_SECONDS = int(os.environ.get("SPARK_API_TOKEN_SECONDS", "2592000"))
except ValueError as error:
    raise ImproperlyConfigured("SPARK_API_TOKEN_SECONDS must be a whole number.") from error
if not 60 <= SPARK_API_TOKEN_SECONDS <= 2592000:
    raise ImproperlyConfigured("SPARK_API_TOKEN_SECONDS must be between 60 and 2592000.")


def local_secret():
    path = DATA_DIR / "secret-key"
    DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not path.exists():
        with tempfile.NamedTemporaryFile(mode="w", dir=DATA_DIR) as handle:
            handle.write(secrets.token_urlsafe(64))
            handle.flush()
            try:
                os.link(handle.name, path)
            except FileExistsError:
                pass
    return path.read_text().strip()


SECRET_KEY = os.environ.get("SPARK_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set SPARK_SECRET_KEY before disabling debug mode.")
    SECRET_KEY = local_secret()

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("SPARK_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]").split(",")
    if host.strip()
]
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts.apps.AccountsConfig",
    "products",
    "validation",
    "community",
    "api.apps.ApiConfig",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "accounts.firebase.FirebaseErrors",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "spark.urls"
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
                "accounts.context.navigation",
            ],
        },
    },
]
WSGI_APPLICATION = "spark.wsgi.application"
DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA_DIR / "spark.sqlite3",
        "OPTIONS": {"timeout": 15, "transaction_mode": "IMMEDIATE"},
    },
}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = DATA_DIR / "uploads"
PRODUCT_MEDIA_ROOT = MEDIA_ROOT
MEDIA_URL = "/protected-upload/"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "home"

SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
FILE_UPLOAD_PERMISSIONS = 0o600
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o700
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 10
DATA_UPLOAD_MAX_MEMORY_SIZE = 512 * 1024

# Only enable remote authentication with the registered web app's configuration.
FIREBASE_PROJECT = "spark-9484c"
FIREBASE_CONFIG = {}
firebase_config_path = DATA_DIR / "firebase-web.json"
if not DEBUG and not firebase_config_path.exists() and "test" not in sys.argv:
    raise ImproperlyConfigured("Missing firebase-web.json in SPARK_DATA_DIR.")
if firebase_config_path.exists() and "test" not in sys.argv:
    FIREBASE_CONFIG = json.loads(firebase_config_path.read_text())
    if (FIREBASE_CONFIG.get("projectId") != FIREBASE_PROJECT
            or not FIREBASE_CONFIG.get("apiKey") or not FIREBASE_CONFIG.get("appId")):
        raise ImproperlyConfigured("Expected the spark-9484c Firebase web app configuration.")
FIREBASE_EMULATORS = DEBUG and os.environ.get("SPARK_FIREBASE_EMULATORS") == "1"
if FIREBASE_EMULATORS:
    if "test" not in sys.argv and DATA_DIR.resolve() == (BASE_DIR / "data").resolve():
        raise ImproperlyConfigured("Set a separate SPARK_DATA_DIR for demo accounts.")
    FIREBASE_CONFIG = {"projectId": "demo-spark", "apiKey": "demo-spark", "appId": "demo-spark"}
