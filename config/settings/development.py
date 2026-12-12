"""Ambiente persistente local. Nunca herda uma conexão PostgreSQL genérica."""

import os

from django.core.exceptions import ImproperlyConfigured


def dev_required(name):
    value = os.environ.get(name)
    if not value:
        raise ImproperlyConfigured(f"Variável obrigatória ausente: {name}")
    return value


dev_secret = dev_required("MIVOTE_DEV_SECRET_KEY")
dev_password = dev_required("MIVOTE_DEV_DB_PASSWORD")

# base.py exige POSTGRES_* na importação. Substituir todos explicitamente
# impede que variáveis de outro ambiente definam o destino do DEV.
os.environ["DJANGO_SECRET_KEY"] = dev_secret
os.environ["POSTGRES_DB"] = "mivote_dev_db"
os.environ["POSTGRES_USER"] = "mivote_dev_user"
os.environ["POSTGRES_PASSWORD"] = dev_password
os.environ["POSTGRES_HOST"] = "127.0.0.1"
os.environ["POSTGRES_PORT"] = "5432"

from .base import *  # noqa: E402,F403

SECRET_KEY = dev_secret
DEBUG = True
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
CSRF_TRUSTED_ORIGINS = []
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": "mivote_dev_db",
    "USER": "mivote_dev_user",
    "PASSWORD": dev_password,
    "HOST": "127.0.0.1",
    "PORT": "5432",
    "CONN_MAX_AGE": 0,
}}
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
MIVOTE_PRESENTER_SIGNUP_OPEN = os.environ.get("MIVOTE_DEV_ALLOW_SIGNUP", "0") == "1"
MIVOTE_PARTICIPATION_BASE_URL = os.environ.get("MIVOTE_PARTICIPATION_BASE_URL", "http://127.0.0.1:8095")
MIVOTE_PRESENCE_NAMESPACE = "mivote:dev:presence"
MIVOTE_PRESENCE_REDIS_URL = os.environ.get("MIVOTE_DEV_REDIS_URL", "")
if MIVOTE_PRESENCE_REDIS_URL:
    CHANNEL_LAYERS = {"default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [MIVOTE_PRESENCE_REDIS_URL], "prefix": "mivote:dev:channels"},
    }}
