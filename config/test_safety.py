"""Bloqueia testes fora dos dois ambientes explicitamente isolados."""

import os

from django.core.exceptions import ImproperlyConfigured
from django.test.runner import DiscoverRunner


SQLITE_SETTINGS = "config.settings.test"
POSTGRESQL_SETTINGS = "config.settings.test_postgresql"
POSTGRESQL_DATABASE = "mivote_test_db"
POSTGRESQL_USER = "mivote_test_user"


def validate_test_target(settings_module, databases):
    if set(databases) != {"default"}:
        raise ImproperlyConfigured("Testes exigem apenas uma conexão default isolada")
    default = databases["default"]
    if settings_module == SQLITE_SETTINGS:
        if default.get("ENGINE") != "django.db.backends.sqlite3" or default.get("NAME") != ":memory:":
            raise ImproperlyConfigured("Testes SQLite exigem banco em memória")
        if default.get("TEST", {}).get("NAME") not in (None, ":memory:"):
            raise ImproperlyConfigured("Nome efetivo do banco SQLite de testes inválido")
        return
    if settings_module == POSTGRESQL_SETTINGS:
        if os.environ.get("MIVOTE_TEST_DB_APPROVED") != "1":
            raise ImproperlyConfigured("Autorização explícita MIVOTE_TEST_DB_APPROVED=1 obrigatória")
        expected = {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": POSTGRESQL_DATABASE,
            "USER": POSTGRESQL_USER,
            "HOST": "127.0.0.1",
            "PORT": "5432",
        }
        if any(str(default.get(key)) != value for key, value in expected.items()):
            raise ImproperlyConfigured("Conexão PostgreSQL de testes não autorizada")
        if default.get("TEST", {}).get("NAME") != POSTGRESQL_DATABASE:
            raise ImproperlyConfigured("Nome efetivo do banco PostgreSQL de testes inválido")
        return
    raise ImproperlyConfigured("Testes exigem config.settings.test ou config.settings.test_postgresql")


def validate_configured_test_target():
    from django.conf import settings

    validate_test_target(settings.SETTINGS_MODULE, settings.DATABASES)


class SafeTestRunner(DiscoverRunner):
    def run_tests(self, test_labels, **kwargs):
        validate_configured_test_target()
        return super().run_tests(test_labels, **kwargs)

    def setup_databases(self, **kwargs):
        validate_configured_test_target()
        return super().setup_databases(**kwargs)
