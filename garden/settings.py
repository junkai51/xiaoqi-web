import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ["GARDEN_SECRET"] + os.getenv("GARDEN_SECRET_EXTRA", "")
DEBUG = os.getenv("GARDEN_DEV") == "1"
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
ROOT_URLCONF = "garden.urls"
TIME_ZONE = "Asia/Shanghai"
LANGUAGE_CODE = "zh-hans"
USE_TZ = True
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "garden",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("PGDATABASE", "garden"),
        "HOST": os.getenv("PGHOST", "127.0.0.1"),
        "PORT": os.getenv("PGPORT", "5432"),
        "USER": os.getenv("PGUSER", "postgres"),
        "PASSWORD": os.getenv("PGPASSWORD", ""),
        "CONN_MAX_AGE": 60,
    }
}
TEMPLATES = [
    {"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}
]
STATIC_URL = "/static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SESSION_COOKIE_HTTPONLY = True
CSRF_FAILURE_VIEW = "garden.views.csrf_failure"

TEMPLATES[0]["OPTIONS"] = {
    "context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
    ]
}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + name}
    for name in (
        "UserAttributeSimilarityValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]

STATIC_ROOT = BASE_DIR / "local" / "collected"
PUBLIC = os.getenv("GARDEN_PUBLIC") == "1"
MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
MIDDLEWARE.insert(3, "garden.webguard.Guard")
WHITENOISE_AUTOREFRESH = not PUBLIC
WHITENOISE_MAX_AGE = 60
WHITENOISE_MIMETYPES = {".webmanifest": "application/manifest+json"}
if PUBLIC:
    from django.core.exceptions import ImproperlyConfigured

    DEBUG = False
    site = os.getenv("GARDEN_HOST") or os.environ.get("RENDER_EXTERNAL_HOSTNAME")
    if not site or "*" in site or len(SECRET_KEY) < 50:
        raise ImproperlyConfigured("请配置站点域名和独立的随机密钥。")
    ALLOWED_HOSTS = [site]
    CSRF_TRUSTED_ORIGINS = ["https://" + site]
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r"^healthz$"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 3600
    SECURE_REFERRER_POLICY = "same-origin"
    DATA_UPLOAD_MAX_MEMORY_SIZE = 65536
    DATA_UPLOAD_MAX_NUMBER_FIELDS = 40
    DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
    if os.environ.get("DATABASE_URL"):
        from psycopg.conninfo import conninfo_to_dict

        conf = conninfo_to_dict(os.environ["DATABASE_URL"])
        DATABASES["default"].update(
            NAME=conf["dbname"],
            USER=conf["user"],
            PASSWORD=conf.get("password", ""),
            HOST=conf["host"],
            PORT=conf.get("port", "5432"),
            OPTIONS={"sslmode": conf.get("sslmode", "prefer")},
        )
