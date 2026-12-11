"""Explicitly grant MiVote Express to one demonstrative workspace."""
import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.billing.models import Feature, TenantFeatureGrant
from apps.tenants.models import Tenant


class Command(BaseCommand):
    help = "Habilita MiVote Express somente para um tenant demonstrativo explícito."

    def add_arguments(self, parser):
        parser.add_argument("tenant_id", help="UUID do workspace demonstrativo")

    def handle(self, *args, **options):
        if os.environ.get("DJANGO_SETTINGS_MODULE") != "config.settings.demo":
            raise CommandError("Comando disponível somente em config.settings.demo.")
        database = settings.DATABASES["default"]
        if database["ENGINE"] != "django.db.backends.postgresql" or database["NAME"] != "mivote_demo_db":
            raise CommandError("Banco demonstrativo inesperado.")
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(), current_user")
            name, user = cursor.fetchone()
        if (name, user) != ("mivote_demo_db", "mivote_demo_user"):
            raise CommandError("Conexão PostgreSQL não corresponde à identidade DEMO.")
        try:
            tenant = Tenant.objects.get(pk=options["tenant_id"], is_active=True)
        except (Tenant.DoesNotExist, ValueError) as exc:
            raise CommandError("Workspace demonstrativo inexistente.") from exc
        feature, _ = Feature.objects.get_or_create(code="bulk_question_import", defaults={"name": "MiVote Express"})
        with transaction.atomic():
            TenantFeatureGrant.objects.update_or_create(
                tenant=tenant, feature=feature, defaults={"enabled": True, "limit": 100},
            )
        self.stdout.write(self.style.SUCCESS(f"MiVote Express habilitado para {tenant.pk}."))
