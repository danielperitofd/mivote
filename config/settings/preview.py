"""Private online preview, isolated from local development and other deployments."""
import os
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured


def required(name):
    value = os.environ.get(name, "")
    if not value or value.startswith("REPLACE_WITH_"):
        raise ImproperlyConfigured(f"Variável PREVIEW obrigatória ausente: {name}")
    return value


preview_secret = required("MIVOTE_PREVIEW_SECRET_KEY")
preview_password = required("MIVOTE_PREVIEW_DB_PASSWORD")
preview_redis = required("MIVOTE_PREVIEW_REDIS_URL")
parts = urlsplit(preview_redis)
try:
    redis_port = parts.port
except ValueError as exc:
    raise ImproperlyConfigured("Porta Redis PREVIEW inválida") from exc
if (parts.scheme != "redis" or parts.hostname != "127.0.0.1" or redis_port != 6382
        or not parts.password or parts.username or parts.path not in ("", "/0")
        or parts.query or parts.fragment or "REPLACE_WITH_" in preview_redis):
    raise ImproperlyConfigured("Redis PREVIEW exige senha e porta exclusiva 6382 em loopback")

# Explicitly override all generic database and payment variables before importing base.
os.environ["DJANGO_SECRET_KEY"] = preview_secret
os.environ["POSTGRES_DB"] = "mivote_dev_db"
os.environ["POSTGRES_USER"] = "mivote_dev_user"
os.environ["POSTGRES_PASSWORD"] = preview_password
os.environ["POSTGRES_HOST"] = "127.0.0.1"
os.environ["POSTGRES_PORT"] = "5432"
os.environ["MIVOTE_STRIPE_ENABLED"] = "0"
os.environ["MIVOTE_STRIPE_PIX_ENABLED"] = "0"
os.environ["MIVOTE_STRIPE_SECRET_KEY"] = ""
os.environ["MIVOTE_STRIPE_WEBHOOK_SECRET"] = ""
os.environ["GOOGLE_CLIENT_ID"] = ""
os.environ["GOOGLE_CLIENT_SECRET"] = ""

from .base import *  # noqa: E402,F403

SECRET_KEY = preview_secret
DEBUG = False
ALLOWED_HOSTS = ["mivote-dev.miroutepe.com.br", "mivote-ceo.miroutepe.com.br"]
CSRF_TRUSTED_ORIGINS = [f"https://{host}" for host in ALLOWED_HOSTS]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SESSION_COOKIE_DOMAIN = None
CSRF_COOKIE_DOMAIN = None
MIDDLEWARE = ["config.preview_access.PreviewAccessMiddleware", *MIDDLEWARE]
MIDDLEWARE.insert(1, "config.preview_access.CeoHomeMiddleware")
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql", "NAME": "mivote_dev_db",
    "USER": "mivote_dev_user", "PASSWORD": preview_password,
    "HOST": "127.0.0.1", "PORT": "5432", "CONN_MAX_AGE": 0,
    "OPTIONS": {"connect_timeout": 2},
}}
CHANNEL_LAYERS = {"default": {"BACKEND": "channels_redis.core.RedisChannelLayer",
    "CONFIG": {"hosts": [preview_redis], "prefix": "mivote:preview:channels"}}}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache",
    "LOCATION": preview_redis, "KEY_PREFIX": "mivote:preview:cache", "TIMEOUT": 300}}
MIVOTE_PRESENCE_NAMESPACE = "mivote:preview:presence"
MIVOTE_PRESENCE_REDIS_URL = preview_redis
MIVOTE_PARTICIPATION_BASE_URL = "https://mivote-dev.miroutepe.com.br"
MIVOTE_PRESENTER_SIGNUP_OPEN = False
MIVOTE_GOOGLE_LOGIN_ENABLED = False
SOCIALACCOUNT_AUTO_SIGNUP = False
SOCIALACCOUNT_PROVIDERS = {}
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = "MiVote Preview <preview@mivote.invalid>"
STATIC_ROOT = BASE_DIR / ".preview-staticfiles"
MIVOTE_STRIPE_ENABLED = False
MIVOTE_STRIPE_PIX_ENABLED = False

# Kept outside Git. Connector validates Access JWT on every request, including WebSocket.
MIVOTE_PREVIEW_ACCESS_ISSUER = required("MIVOTE_PREVIEW_ACCESS_ISSUER")
MIVOTE_PREVIEW_ACCESS_AUD_DEV = required("MIVOTE_PREVIEW_ACCESS_AUD_DEV")
MIVOTE_PREVIEW_ACCESS_AUD_CEO = required("MIVOTE_PREVIEW_ACCESS_AUD_CEO")
MIVOTE_PREVIEW_ACCESS_EMAIL = required("MIVOTE_PREVIEW_ACCESS_EMAIL").lower()
if (not MIVOTE_PREVIEW_ACCESS_ISSUER.startswith("https://")
        or not MIVOTE_PREVIEW_ACCESS_ISSUER.endswith(".cloudflareaccess.com")
        or "REPLACE_WITH_" in MIVOTE_PREVIEW_ACCESS_ISSUER
        or MIVOTE_PREVIEW_ACCESS_AUD_DEV == MIVOTE_PREVIEW_ACCESS_AUD_CEO
        or "@" not in MIVOTE_PREVIEW_ACCESS_EMAIL):
    raise ImproperlyConfigured("Identidade Cloudflare Access PREVIEW inválida")
