"""Identidade obrigatória do banco persistente local."""

from django.core.exceptions import ImproperlyConfigured


def validate_dev_target(settings_module, databases):
    expected = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "mivote_dev_db",
        "USER": "mivote_dev_user",
        "HOST": "127.0.0.1",
        "PORT": "5432",
    }
    if settings_module != "config.settings.development" or set(databases) != {"default"}:
        raise ImproperlyConfigured("Operação demonstrativa exige configuração DEV exclusiva")
    default = databases["default"]
    if any(str(default.get(key)) != value for key, value in expected.items()) or not default.get("PASSWORD"):
        raise ImproperlyConfigured("Banco DEV persistente não autorizado")
