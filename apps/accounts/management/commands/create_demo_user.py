"""Cria somente a conta comum de demonstração no banco DEV local."""

from getpass import getpass

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.tenants.services import provision_personal_tenant
from config.dev_safety import validate_dev_target


DEMO_EMAIL = "demo@mivote.invalid"


class Command(BaseCommand):
    help = "Cria uma conta comum e workspace Free exclusivos do DEV local."

    def handle(self, *args, **options):
        # A validação precede qualquer consulta ao banco ou leitura de senha.
        validate_dev_target(settings.SETTINGS_MODULE, settings.DATABASES)
        User = get_user_model()
        if User.objects.filter(email=DEMO_EMAIL).exists():
            user = User.objects.get(email=DEMO_EMAIL)
            if not user.is_active or user.is_staff or user.is_superuser:
                raise CommandError("Conta demonstrativa inconsistente; corrija manualmente no DEV")
            if not EmailAddress.objects.filter(user=user, email=DEMO_EMAIL, verified=True).exists():
                raise CommandError("E-mail demonstrativo inconsistente; corrija manualmente no DEV")
            tenant = provision_personal_tenant(user)
            self.stdout.write(self.style.SUCCESS(f"Conta demonstrativa existente: {DEMO_EMAIL}; workspace {tenant.name}"))
            return

        password = getpass("Senha local da conta demonstrativa: ")
        confirmation = getpass("Repita a senha: ")
        if password != confirmation:
            raise CommandError("As senhas não coincidem")
        validate_password(password)
        with transaction.atomic():
            user = User.objects.create_user(email=DEMO_EMAIL, password=password)
            EmailAddress.objects.create(user=user, email=DEMO_EMAIL, verified=True, primary=True)
            tenant = provision_personal_tenant(user)
        self.stdout.write(self.style.SUCCESS(f"Conta demonstrativa criada: {DEMO_EMAIL}; workspace {tenant.name}"))
