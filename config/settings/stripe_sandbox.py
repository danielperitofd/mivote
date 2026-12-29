"""Stripe test-mode rehearsal on a separate, trusted host only."""
import os
import re
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured


def required(name):
    value = os.environ.get(name, "").strip()
    if not value or value.startswith("REPLACE_WITH_"):
        raise ImproperlyConfigured(f"Configuração Stripe Sandbox obrigatória ausente: {name}")
    return value


if os.environ.get("MIVOTE_STRIPE_SANDBOX_CONFIRM_ISOLATED") != "1":
    raise ImproperlyConfigured("Stripe Sandbox exige confirmação de host independente")

for name in ("MIVOTE_STRIPE_SECRET_KEY", "MIVOTE_STRIPE_WEBHOOK_SECRET",
             "MIVOTE_STRIPE_PORTAL_CONFIGURATION_ID"):
    if os.environ.get(name):
        raise ImproperlyConfigured("Credenciais Stripe genéricas não são aceitas no Sandbox")
if (os.environ.get("MIVOTE_STRIPE_ENVIRONMENT") == "live"
        or os.environ.get("MIVOTE_STRIPE_PIX_ENABLED") == "1"
        or os.environ.get("STRIPE_API_KEY", "").startswith("sk_live_")):
    raise ImproperlyConfigured("Stripe Live e PIX são proibidos no Sandbox")

sandbox_host = required("MIVOTE_STRIPE_SANDBOX_HOST").lower()
if (not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", sandbox_host)
        or "." not in sandbox_host or ".." in sandbox_host
        or sandbox_host in {"mivote.miroutepe.com.br", "mivote-dev.miroutepe.com.br",
                            "mivote-ceo.miroutepe.com.br"}):
    raise ImproperlyConfigured("Host Stripe Sandbox inválido ou em uso")

sandbox_secret = required("MIVOTE_STRIPE_SANDBOX_DJANGO_SECRET_KEY")
sandbox_db_password = required("MIVOTE_STRIPE_SANDBOX_DB_PASSWORD")
sandbox_redis = required("MIVOTE_STRIPE_SANDBOX_REDIS_URL")
redis = urlsplit(sandbox_redis)
try:
    redis_port = redis.port
except ValueError as exc:
    raise ImproperlyConfigured("Porta Redis Stripe Sandbox inválida") from exc
if (redis.scheme != "redis" or redis.hostname != "127.0.0.1" or redis_port != 6383
        or not redis.password or redis.username or redis.path not in ("", "/0")
        or redis.query or redis.fragment):
    raise ImproperlyConfigured("Redis Stripe Sandbox exige senha e porta exclusiva 6383 em loopback")

stripe_key = required("MIVOTE_STRIPE_SANDBOX_STRIPE_SECRET_KEY")
webhook_secret = required("MIVOTE_STRIPE_SANDBOX_WEBHOOK_SECRET")
portal_id = required("MIVOTE_STRIPE_SANDBOX_PORTAL_CONFIGURATION_ID")
if (not stripe_key.startswith("sk_test_") or not webhook_secret.startswith("whsec_")
        or not portal_id.startswith("bpc_")):
    raise ImproperlyConfigured("Somente credenciais Stripe de teste são permitidas")

# Replace generic variables before base imports them. No DEV/DEMO/CEO destination is inherited.
os.environ["DJANGO_SECRET_KEY"] = sandbox_secret
os.environ["POSTGRES_DB"] = "mivote_stripe_sandbox_db"
os.environ["POSTGRES_USER"] = "mivote_stripe_sandbox_user"
os.environ["POSTGRES_PASSWORD"] = sandbox_db_password
os.environ["POSTGRES_HOST"] = "127.0.0.1"
os.environ["POSTGRES_PORT"] = "5432"
os.environ["DJANGO_ALLOWED_HOSTS"] = sandbox_host
os.environ["DJANGO_CSRF_TRUSTED_ORIGINS"] = f"https://{sandbox_host}"
os.environ["MIVOTE_STRIPE_ENABLED"] = "1"
os.environ["MIVOTE_STRIPE_ENVIRONMENT"] = "test"
os.environ["MIVOTE_STRIPE_SECRET_KEY"] = stripe_key
os.environ["MIVOTE_STRIPE_WEBHOOK_SECRET"] = webhook_secret
os.environ["MIVOTE_STRIPE_RETURN_ORIGIN"] = f"https://{sandbox_host}"
os.environ["MIVOTE_STRIPE_PORTAL_CONFIGURATION_ID"] = portal_id
os.environ["MIVOTE_STRIPE_PIX_ENABLED"] = "0"
os.environ["GOOGLE_CLIENT_ID"] = ""
os.environ["GOOGLE_CLIENT_SECRET"] = ""

from .base import *  # noqa: E402,F403

SECRET_KEY = sandbox_secret
DEBUG = False
ALLOWED_HOSTS = [sandbox_host]
CSRF_TRUSTED_ORIGINS = [f"https://{sandbox_host}"]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_NAME = "mivote_stripe_sandbox_sessionid"
SESSION_COOKIE_DOMAIN = None
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_NAME = "mivote_stripe_sandbox_csrftoken"
CSRF_COOKIE_DOMAIN = None
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql", "NAME": "mivote_stripe_sandbox_db",
    "USER": "mivote_stripe_sandbox_user", "PASSWORD": sandbox_db_password,
    "HOST": "127.0.0.1", "PORT": "5432", "CONN_MAX_AGE": 0,
    "OPTIONS": {"connect_timeout": 2},
}}
CHANNEL_LAYERS = {"default": {"BACKEND": "channels_redis.core.RedisChannelLayer",
    "CONFIG": {"hosts": [sandbox_redis], "prefix": "mivote:stripe-sandbox:channels"}}}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache",
    "LOCATION": sandbox_redis, "KEY_PREFIX": "mivote:stripe-sandbox:cache", "TIMEOUT": 300}}
MIVOTE_PRESENCE_NAMESPACE = "mivote:stripe-sandbox:presence"
MIVOTE_PRESENCE_REDIS_URL = sandbox_redis
STATIC_ROOT = BASE_DIR / ".stripe-sandbox-staticfiles"
MIVOTE_PARTICIPATION_BASE_URL = f"https://{sandbox_host}"
MIVOTE_PRESENTER_SIGNUP_OPEN = False
MIVOTE_GOOGLE_LOGIN_ENABLED = False
SOCIALACCOUNT_AUTO_SIGNUP = False
SOCIALACCOUNT_PROVIDERS = {}
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = "MiVote Stripe Sandbox <sandbox@mivote.invalid>"
MIVOTE_STRIPE_ENABLED = True
MIVOTE_STRIPE_ENVIRONMENT = "test"
MIVOTE_STRIPE_PIX_ENABLED = False
