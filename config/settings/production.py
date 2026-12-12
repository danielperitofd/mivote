"""Future commercial environment; configure only on an isolated trusted host."""
from urllib.parse import urlsplit

from .base import *  # noqa: F403

if not ALLOWED_HOSTS or any("*" in host or "/" in host for host in ALLOWED_HOSTS):
    raise ImproperlyConfigured("Configure hosts específicos de produção")
if not CSRF_TRUSTED_ORIGINS or any(not origin.startswith("https://") for origin in CSRF_TRUSTED_ORIGINS):
    raise ImproperlyConfigured("Configure origens CSRF HTTPS de produção")

DEBUG = False
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
DATABASES["default"].setdefault("OPTIONS", {})["connect_timeout"] = 2

REDIS_URL = required("REDIS_URL")
redis_parts = urlsplit(REDIS_URL)
if redis_parts.scheme not in ("redis", "rediss") or not redis_parts.hostname or not redis_parts.password:
    raise ImproperlyConfigured("Redis de produção deve ser exclusivo e autenticado")
CHANNEL_LAYERS = {"default": {
    "BACKEND": "channels_redis.core.RedisChannelLayer",
    "CONFIG": {"hosts": [REDIS_URL], "prefix": "mivote:prod:channels"},
}}
CACHES = {"default": {
    "BACKEND": "django.core.cache.backends.redis.RedisCache",
    "LOCATION": REDIS_URL, "KEY_PREFIX": "mivote:prod:cache", "TIMEOUT": 300,
}}
MIVOTE_PRESENCE_NAMESPACE = "mivote:prod:presence"
MIVOTE_PRESENCE_REDIS_URL = REDIS_URL
MIVOTE_PRESENTER_SIGNUP_OPEN = False
MIVOTE_GOOGLE_LOGIN_ENABLED = env("MIVOTE_GOOGLE_LOGIN_ENABLED", "0") == "1"
SOCIALACCOUNT_AUTO_SIGNUP = False
if MIVOTE_GOOGLE_LOGIN_ENABLED:
    if not env("GOOGLE_CLIENT_ID") or not env("GOOGLE_CLIENT_SECRET"):
        raise ImproperlyConfigured("Google habilitado sem cliente OAuth de produção")
else:
    SOCIALACCOUNT_PROVIDERS = {}

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = required("MIVOTE_PROD_EMAIL_HOST")
try:
    EMAIL_PORT = int(required("MIVOTE_PROD_EMAIL_PORT"))
except ValueError as exc:
    raise ImproperlyConfigured("Porta SMTP de produção inválida") from exc
if not 1 <= EMAIL_PORT <= 65535:
    raise ImproperlyConfigured("Porta SMTP de produção inválida")
EMAIL_HOST_USER = required("MIVOTE_PROD_EMAIL_USER")
EMAIL_HOST_PASSWORD = required("MIVOTE_PROD_EMAIL_PASSWORD")
EMAIL_USE_TLS = True
EMAIL_TIMEOUT = 5
DEFAULT_FROM_EMAIL = required("MIVOTE_PROD_FROM_EMAIL")
MIVOTE_PARTICIPATION_BASE_URL = required("MIVOTE_PARTICIPATION_BASE_URL")
if not MIVOTE_PARTICIPATION_BASE_URL.startswith("https://"):
    raise ImproperlyConfigured("URL de participação de produção deve usar HTTPS")
