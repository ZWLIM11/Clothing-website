import os, secrets
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
env = os.environ.get
DEBUG = env("PRODUCTION") != "1"
SECRET_KEY = env("SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set SECRET_KEY")
    p = BASE_DIR / ".local-key"
    if not p.exists():
        p.write_text(secrets.token_urlsafe(60))
    SECRET_KEY = p.read_text()
ALLOWED_HOSTS = env(
    "ALLOWED_HOSTS", env("RENDER_EXTERNAL_HOSTNAME") or "localhost,127.0.0.1"
).split(",")
INSTALLED_APPS = [
    "django.contrib." + n
    for n in ["admin", "auth", "contenttypes", "sessions", "messages", "staticfiles"]
] + ["shop"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "shop.streaming.async_files",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "shop.security.Guard",
]
ROOT_URLCONF = "studio.urls"
TEMPLATES = [
    dict(
        BACKEND="django.template.backends.django.DjangoTemplates",
        DIRS=[BASE_DIR / "templates"],
        APP_DIRS=True,
        OPTIONS={
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "shop.views.context",
            ]
        },
    )
]
WSGI_APPLICATION = "studio.wsgi.application"
DATABASES = {
    "default": dict(
        ENGINE="django.db.backends.sqlite3",
        NAME=BASE_DIR / "orders.sqlite3",
        OPTIONS={"transaction_mode": "IMMEDIATE", "timeout": 15},
    )
}
if env("DATABASE_URL"):
    from psycopg import ProgrammingError
    from psycopg.conninfo import conninfo_to_dict

    try:
        params = conninfo_to_dict(env("DATABASE_URL"))
    except ProgrammingError:
        raise ImproperlyConfigured(
            "DATABASE_URL is not a valid PostgreSQL URL"
        ) from None
    if not params.get("dbname") or not params.get("host"):
        raise ImproperlyConfigured(
            "DATABASE_URL must identify a PostgreSQL host and database"
        )
    params.setdefault("sslmode", "require")
    DATABASES["default"] = dict(
        ENGINE="django.db.backends.postgresql",
        NAME=params.pop("dbname"),
        OPTIONS=params,
    )
elif env("POSTGRES_HOST"):
    DATABASES["default"] = dict(
        ENGINE="django.db.backends.postgresql",
        HOST=env("POSTGRES_HOST"),
        PORT=env("POSTGRES_PORT", "5432"),
        NAME=env("POSTGRES_DB"),
        USER=env("POSTGRES_USER"),
        PASSWORD=env("POSTGRES_PASSWORD"),
        OPTIONS={"sslmode": env("POSTGRES_SSLMODE", "prefer")},
    )
elif not DEBUG:
    raise ImproperlyConfigured("Production requires PostgreSQL")
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + n}
    for n in [
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    ]
]
LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Asia/Kuala_Lumpur"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
WHITENOISE_MIMETYPES = {".webmanifest": "application/manifest+json"}
STATIC_ROOT = BASE_DIR / "collected"
MEDIA_ROOT = Path(env("PRIVATE_ROOT", str(BASE_DIR / "private")))
if env("DATABASE_FILE_STORAGE") == "1":
    STORAGES = {
        "default": {"BACKEND": "shop.storage.DatabaseFileStorage"},
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        },
    }
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/login/"
STOREFRONT_URL = env("STOREFRONT_URL", "https://clothing-website.limziwei2004.workers.dev").rstrip("/")
GA_MEASUREMENT_ID = env("GA_MEASUREMENT_ID","")
SEARCH_CONSOLE_TOKEN = env("SEARCH_CONSOLE_TOKEN","")
LOGIN_REDIRECT_URL = "/projects/"
LOGOUT_REDIRECT_URL = "/"
EMAIL_BACKEND = (
    "django.core.mail.backends.console.EmailBackend"
    if DEBUG and not env("EMAIL_HOST")
    else "django.core.mail.backends.smtp.EmailBackend"
)
EMAIL_HOST = env("EMAIL_HOST", "localhost")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env("EMAIL_TLS", "1") == "1"
EMAIL_TIMEOUT = 12
EMAIL_DELIVERY_ENABLED = env("EMAIL_DELIVERY_ENABLED", "1" if DEBUG else "0") == "1"
SEND_NOTICES_ON_COMMIT = env("SEND_NOTICES_ON_COMMIT") == "1"
DEFAULT_FROM_EMAIL = env("FROM_EMAIL", "studio@example.invalid")
SITE_URL = env(
    "SITE_URL", env("RENDER_EXTERNAL_URL") or "http://127.0.0.1:8000"
).rstrip("/")
if not DEBUG and not SITE_URL.startswith("https://"):
    raise ImproperlyConfigured("Configure an HTTPS SITE_URL")
if (
    not DEBUG
    and EMAIL_DELIVERY_ENABLED
    and not (env("FROM_EMAIL") and env("EMAIL_HOST"))
):
    raise ImproperlyConfigured("Configure SMTP before enabling email delivery")
SECURE_SSL_REDIRECT = SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
if env("TRUST_PROXY") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
STAFF_MFA = not DEBUG or env("STAFF_MFA") == "1"
SESSION_COOKIE_AGE = 28800
PASSWORD_RESET_TIMEOUT = 3600
DATA_UPLOAD_MAX_MEMORY_SIZE = 9000000
FILE_UPLOAD_MAX_MEMORY_SIZE = 1000000
