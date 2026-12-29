"""Read-only database identity gate for the future Stripe Sandbox host."""
from django.core.exceptions import ImproperlyConfigured

EXPECTED = ("mivote_stripe_sandbox_db", "mivote_stripe_sandbox_user", "127.0.0.1", 5432)


def validate_stripe_sandbox_connection(settings_module, databases, connection):
    if settings_module != "config.settings.stripe_sandbox" or set(databases) != {"default"}:
        raise ImproperlyConfigured("Stripe Sandbox exige settings exclusivas")
    database = databases["default"]
    try:
        configured = (database.get("NAME"), database.get("USER"), database.get("HOST"),
                      int(database.get("PORT", 0)))
    except (TypeError, ValueError) as exc:
        raise ImproperlyConfigured("Porta PostgreSQL Stripe Sandbox inválida") from exc
    if (database.get("ENGINE") != "django.db.backends.postgresql"
            or configured != EXPECTED or not database.get("PASSWORD")):
        raise ImproperlyConfigured("Destino PostgreSQL Stripe Sandbox inválido")
    with connection.cursor() as cursor:
        cursor.execute("select current_database(), current_user, host(inet_server_addr()), inet_server_port()")
        actual = cursor.fetchone()
    if actual != EXPECTED:
        raise ImproperlyConfigured("Identidade da conexão PostgreSQL Stripe Sandbox inválida")
