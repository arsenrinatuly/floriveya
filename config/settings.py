import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.environ.get("DJANGO_DEBUG", "0" if os.environ.get("VERCEL") else "1") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "local-development-only" if DEBUG else "")
if not SECRET_KEY:
    raise RuntimeError("Set DJANGO_SECRET_KEY")
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
CSRF_TRUSTED_ORIGINS = os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS") else []
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "marketplace", "rest_framework",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware", "marketplace.i18n.SiteLanguageMiddleware", "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware", "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates", "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True, "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages", "marketplace.i18n.locale_context",
    ]},
}]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
if os.environ.get("POSTGRES_HOST") and not (os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")):
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.postgresql", "HOST": os.environ["POSTGRES_HOST"],
        "PORT": os.environ.get("POSTGRES_PORT", "5432"), "NAME": os.environ["POSTGRES_DB"],
        "USER": os.environ["POSTGRES_USER"], "PASSWORD": os.environ["POSTGRES_PASSWORD"],
    }
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + name}
    for name in ["UserAttributeSimilarityValidator", "MinimumLengthValidator",
                 "CommonPasswordValidator", "NumericPasswordValidator"]
]
LANGUAGE_CODE = "ru"
TIME_ZONE = "Asia/Almaty"
USE_TZ = True
INVOICE_WAIT_HOURS = int(os.environ.get("FLORIVEYA_INVOICE_WAIT_HOURS", "24"))
if INVOICE_WAIT_HOURS < 1:
    raise RuntimeError("FLORIVEYA_INVOICE_WAIT_HOURS must be at least 1")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(os.environ.get("DJANGO_MEDIA_ROOT", str(BASE_DIR / "media")))
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
if os.environ.get("DJANGO_TRUST_HTTPS_PROXY") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
GEOLOCATION_FROM_VERCEL = bool(os.environ.get("VERCEL"))
AUTH_TRUST_FORWARDED_FOR = bool(os.environ.get("VERCEL")) or os.environ.get("DJANGO_AUTH_TRUST_FORWARDED_FOR") == "1"
CSRF_FAILURE_VIEW = "marketplace.views.csrf_failure"

# Vercel functions use a managed PostgreSQL database and database-backed uploads.
if os.environ.get("VERCEL"):
    DEBUG = False
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    for hostname_key in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
        hostname = os.environ.get(hostname_key)
        if hostname:
            ALLOWED_HOSTS.append(hostname)
            CSRF_TRUSTED_ORIGINS.append("https://" + hostname)
    STORAGES = {
        "default": {"BACKEND": "marketplace.storage.DatabaseMediaStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }

database_url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
if database_url:
    import dj_database_url

    DATABASES["default"] = dj_database_url.parse(database_url, conn_max_age=0)
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
elif os.environ.get("VERCEL"):
    raise RuntimeError("Connect PostgreSQL with DATABASE_URL before running Django on Vercel.")

PUBLIC_DEMO = os.environ.get("FLORIVEYA_PUBLIC_DEMO") == "1"
if PUBLIC_DEMO:
    X_FRAME_OPTIONS = "DENY"

PLATFORM_OPERATOR = os.environ.get("FLORIVEYA_OPERATOR", "")
PLATFORM_CONTACT = os.environ.get("FLORIVEYA_CONTACT_EMAIL", "")

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_TRANSLATION_MODEL = os.environ.get("FLORIVEYA_GEMINI_MODEL", "gemini-3.1-flash-lite")
BOOKING_DAYS = 30
