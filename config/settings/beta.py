"""Beta privada em VPS independente. Credenciais exclusivamente no ambiente."""

import os
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured


def beta_required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"Variável Beta obrigatória ausente: {name}")
    return value


beta_secret = beta_required("MIVOTE_BETA_SECRET_KEY")
beta_password = beta_required("MIVOTE_BETA_DB_PASSWORD")
beta_redis_url = beta_required("MIVOTE_BETA_REDIS_URL")
beta_host = os.environ.get("MIVOTE_BETA_HOST", "beta.mivote.miroutepe.com.br").strip().lower()
if not beta_host or any(char in beta_host for char in "/:* ") or "." not in beta_host:
    raise ImproperlyConfigured("Hostname Beta inválido")
redis_parts = urlsplit(beta_redis_url)
try:
    beta_redis_port = redis_parts.port
except ValueError as exc:
    raise ImproperlyConfigured("Porta Redis Beta inválida") from exc
if redis_parts.scheme not in ("redis", "rediss") or redis_parts.hostname not in ("127.0.0.1", "localhost") or beta_redis_port != 6381 or not redis_parts.password:
    raise ImproperlyConfigured("Redis Beta exige porta dedicada 6381 em loopback e senha exclusiva")

# Base não herda destino nem segredo de variáveis genéricas do processo.
os.environ["DJANGO_SECRET_KEY"] = beta_secret
os.environ["POSTGRES_DB"] = "mivote_beta_db"
os.environ["POSTGRES_USER"] = "mivote_beta_user"
os.environ["POSTGRES_PASSWORD"] = beta_password
os.environ["POSTGRES_HOST"] = "127.0.0.1"
os.environ["POSTGRES_PORT"] = "5432"

from .base import *  # noqa: E402,F403

SECRET_KEY = beta_secret
DEBUG = False
ALLOWED_HOSTS = [beta_host]
CSRF_TRUSTED_ORIGINS = [f"https://{beta_host}"]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
MIVOTE_PARTICIPATION_BASE_URL = f"https://{beta_host}"
MIVOTE_PRESENTER_SIGNUP_OPEN = False
MIVOTE_GOOGLE_LOGIN_ENABLED = False
SOCIALACCOUNT_AUTO_SIGNUP = False
SOCIALACCOUNT_PROVIDERS = {}
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": "mivote_beta_db", "USER": "mivote_beta_user", "PASSWORD": beta_password,
    "HOST": "127.0.0.1", "PORT": "5432", "CONN_MAX_AGE": 0, "OPTIONS": {"connect_timeout": 2},
}}
CHANNEL_LAYERS = {"default": {
    "BACKEND": "channels_redis.core.RedisChannelLayer",
    "CONFIG": {"hosts": [beta_redis_url], "prefix": "mivote:beta:channels"},
}}
CACHES = {"default": {
    "BACKEND": "django.core.cache.backends.redis.RedisCache",
    "LOCATION": beta_redis_url,
    "KEY_PREFIX": "mivote:beta:cache",
    "TIMEOUT": 300,
}}
MIVOTE_PRESENCE_NAMESPACE = "mivote:beta:presence"
MIVOTE_PRESENCE_REDIS_URL = beta_redis_url
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = beta_required("MIVOTE_BETA_EMAIL_HOST")
EMAIL_PORT = int(beta_required("MIVOTE_BETA_EMAIL_PORT"))
EMAIL_HOST_USER = beta_required("MIVOTE_BETA_EMAIL_USER")
EMAIL_HOST_PASSWORD = beta_required("MIVOTE_BETA_EMAIL_PASSWORD")
EMAIL_USE_TLS = True
DEFAULT_FROM_EMAIL = beta_required("MIVOTE_BETA_FROM_EMAIL")
