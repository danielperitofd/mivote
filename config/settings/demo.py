"""Demonstração temporária isolada; nunca herda destinos de outros ambientes."""

import os
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured


def demo_required(name):
    value = os.environ.get(name, "").strip()
    if not value or value.startswith("REPLACE_WITH_"):
        raise ImproperlyConfigured(f"Variável DEMO obrigatória ausente: {name}")
    return value


demo_secret = demo_required("MIVOTE_DEMO_SECRET_KEY")
demo_password = demo_required("MIVOTE_DEMO_DB_PASSWORD")
demo_redis_url = demo_required("MIVOTE_DEMO_REDIS_URL")
redis_parts = urlsplit(demo_redis_url)
try:
    redis_port = redis_parts.port
except ValueError as exc:
    raise ImproperlyConfigured("Porta Redis DEMO inválida") from exc
if (
    redis_parts.scheme != "redis"
    or redis_parts.hostname != "127.0.0.1"
    or redis_port != 6381
    or not redis_parts.password
):
    raise ImproperlyConfigured("Redis DEMO exige senha exclusiva em 127.0.0.1:6381")

# Base exige POSTGRES_*; sentinelas específicas impedem herança de DEV/PROD.
os.environ["DJANGO_SECRET_KEY"] = demo_secret
os.environ["POSTGRES_DB"] = "mivote_demo_db"
os.environ["POSTGRES_USER"] = "mivote_demo_user"
os.environ["POSTGRES_PASSWORD"] = demo_password
os.environ["POSTGRES_HOST"] = "127.0.0.1"
os.environ["POSTGRES_PORT"] = "5432"

from .base import *  # noqa: E402,F403

SECRET_KEY = demo_secret
DEBUG = False
ALLOWED_HOSTS = ["mivote.miroutepe.com.br"]
CSRF_TRUSTED_ORIGINS = ["https://mivote.miroutepe.com.br"]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
MIVOTE_PARTICIPATION_BASE_URL = "https://mivote.miroutepe.com.br"
MIVOTE_PRESENTER_SIGNUP_OPEN = False
MIVOTE_GOOGLE_LOGIN_ENABLED = False
SOCIALACCOUNT_AUTO_SIGNUP = False
SOCIALACCOUNT_PROVIDERS = {}
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": "mivote_demo_db",
    "USER": "mivote_demo_user",
    "PASSWORD": demo_password,
    "HOST": "127.0.0.1",
    "PORT": "5432",
    "CONN_MAX_AGE": 0, "OPTIONS": {"connect_timeout": 2},
}}
CHANNEL_LAYERS = {"default": {
    "BACKEND": "channels_redis.core.RedisChannelLayer",
    "CONFIG": {"hosts": [demo_redis_url], "prefix": "mivote:demo:channels"},
}}
CACHES = {"default": {
    "BACKEND": "django.core.cache.backends.redis.RedisCache",
    "LOCATION": demo_redis_url,
    "KEY_PREFIX": "mivote:demo:cache",
    "TIMEOUT": 300,
}}
MIVOTE_PRESENCE_NAMESPACE = "mivote:demo:presence"
MIVOTE_PRESENCE_REDIS_URL = demo_redis_url
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = "MiVote Demo <demo@mivote.invalid>"
