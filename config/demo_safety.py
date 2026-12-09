"""Confere configuração e identidade real antes de operações DEMO."""

from django.core.exceptions import ImproperlyConfigured


EXPECTED = ("mivote_demo_db", "mivote_demo_user", "127.0.0.1", 5432)


def validate_demo_config(settings_module, databases):
    if settings_module != "config.settings.demo" or set(databases) != {"default"}:
        raise ImproperlyConfigured("Operação DEMO exige settings próprias")
    db = databases["default"]
    actual = (db.get("NAME"), db.get("USER"), db.get("HOST"), int(db.get("PORT", 0)))
    if db.get("ENGINE") != "django.db.backends.postgresql" or actual != EXPECTED or not db.get("PASSWORD"):
        raise ImproperlyConfigured("Banco DEMO configurado incorretamente")


def validate_demo_connection(settings_module, databases, connection):
    validate_demo_config(settings_module, databases)
    with connection.cursor() as cursor:
        cursor.execute("select current_database(), current_user, host(inet_server_addr()), inet_server_port()")
        actual = cursor.fetchone()
    if actual != EXPECTED:
        raise ImproperlyConfigured("Conexão PostgreSQL DEMO inesperada")
