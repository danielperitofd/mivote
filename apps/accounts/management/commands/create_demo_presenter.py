"""Conta fictícia única no banco DEMO; nunca provisiona outros ambientes."""

from getpass import getpass

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.tenants.services import provision_personal_tenant
from config.demo_safety import validate_demo_connection


DEMO_EMAIL = "demo@mivote.invalid"


class Command(BaseCommand):
    help = "Cria uma conta comum fictícia exclusiva da demonstração temporária."

    def handle(self, *args, **options):
        # A verificação efetiva antecede consulta de usuários, prompt e escrita.
        validate_demo_connection(settings.SETTINGS_MODULE, settings.DATABASES, connection)
        User = get_user_model()
        existing = User.objects.filter(email=DEMO_EMAIL).first()
        if existing:
            if not existing.is_active or existing.is_staff or existing.is_superuser:
                raise CommandError("Conta DEMO existente inconsistente")
            if not EmailAddress.objects.filter(user=existing, email=DEMO_EMAIL, verified=True).exists():
                raise CommandError("E-mail DEMO existente não verificado")
            tenant = provision_personal_tenant(existing)
            self.stdout.write(self.style.SUCCESS(f"Conta DEMO existente; workspace {tenant.name}"))
            return
        password = getpass("Senha exclusiva do apresentador DEMO: ")
        if password != getpass("Repita a senha: "):
            raise CommandError("Senhas não coincidem")
        validate_password(password)
        with transaction.atomic():
            user = User.objects.create_user(email=DEMO_EMAIL, password=password)
            EmailAddress.objects.create(user=user, email=DEMO_EMAIL, verified=True, primary=True)
            tenant = provision_personal_tenant(user)
        self.stdout.write(self.style.SUCCESS(f"Conta fictícia DEMO criada; workspace {tenant.name}"))
