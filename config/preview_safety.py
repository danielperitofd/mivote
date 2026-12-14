"""Explicit preview database identity gate for operator preflight."""
from django.core.exceptions import ImproperlyConfigured

EXPECTED = ("mivote_dev_db", "mivote_dev_user", "127.0.0.1", 5432)


def validate_preview_connection(settings_module, databases, connection):
    if settings_module != "config.settings.preview" or set(databases) != {"default"}:
        raise ImproperlyConfigured("Preview exige settings exclusivas")
    database = databases["default"]
    configured = (database.get("NAME"), database.get("USER"), database.get("HOST"), int(database.get("PORT", 0)))
    if database.get("ENGINE") != "django.db.backends.postgresql" or configured != EXPECTED or not database.get("PASSWORD"):
        raise ImproperlyConfigured("Destino PostgreSQL PREVIEW inválido")
    with connection.cursor() as cursor:
        cursor.execute("select current_database(), current_user, host(inet_server_addr()), inet_server_port()")
        actual = cursor.fetchone()
    if actual != EXPECTED:
        raise ImproperlyConfigured("Identidade da conexão PostgreSQL PREVIEW inválida")
