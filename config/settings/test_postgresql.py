"""Somente banco de homologação isolado; nunca herda conexão PostgreSQL de produção."""

import os

from django.core.exceptions import ImproperlyConfigured


def test_db_env(name):
    value = os.environ.get(name)
    if not value:
        raise ImproperlyConfigured(f"Variável obrigatória ausente: {name}")
    return value


TEST_DB_NAME = test_db_env("MIVOTE_TEST_DB_NAME")
TEST_DB_USER = test_db_env("MIVOTE_TEST_DB_USER")
TEST_DB_PASSWORD = test_db_env("MIVOTE_TEST_DB_PASSWORD")
TEST_DB_HOST = test_db_env("MIVOTE_TEST_DB_HOST")
TEST_DB_PORT = test_db_env("MIVOTE_TEST_DB_PORT")

if (
    TEST_DB_NAME != "mivote_test_db"
    or TEST_DB_USER != "mivote_test_user"
    or TEST_DB_HOST != "127.0.0.1"
    or TEST_DB_PORT != "5432"
):
    raise ImproperlyConfigured("Conexão de testes deve apontar ao PostgreSQL isolado autorizado")

# base.py requer estas variáveis na importação. Sentinelas explícitas impedem
# que POSTGRES_* do processo forneçam credenciais ou nome para esta conexão.
os.environ["DJANGO_SECRET_KEY"] = "test-only-key-not-for-deployment"
os.environ["POSTGRES_DB"] = "unused_by_test_postgresql"
os.environ["POSTGRES_USER"] = "unused_by_test_postgresql"
os.environ["POSTGRES_PASSWORD"] = "unused_by_test_postgresql"

from .base import *  # noqa: E402,F403

SECRET_KEY = "test-only-key-not-for-deployment"
ALLOWED_HOSTS = ["testserver", "localhost"]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": TEST_DB_NAME,
    "USER": TEST_DB_USER,
    "PASSWORD": TEST_DB_PASSWORD,
    "HOST": TEST_DB_HOST,
    "PORT": TEST_DB_PORT,
    "CONN_MAX_AGE": 0,
    "TEST": {"NAME": TEST_DB_NAME},
}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
MIVOTE_REQUIRE_COMMERCIAL_CATALOG = False  # Fixtures legadas; testes de cota inicializam o catálogo.
MIVOTE_PRESENCE_NAMESPACE = "mivote:testpg:presence"
MIVOTE_PRESENCE_REDIS_URL = ""

from config.test_safety import validate_configured_test_target  # noqa: E402

validate_configured_test_target()
