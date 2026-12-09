"""Provisiona somente apresentador convidado no banco Beta dedicado."""

from getpass import getpass

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.test import RequestFactory



class Command(BaseCommand):
    help = "Cria uma conta comum convidada na Beta privada; senha interativa."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)

    def handle(self, *args, **options):
        database = settings.DATABASES.get("default", {})
        if (settings.SETTINGS_MODULE != "config.settings.beta" or database.get("NAME") != "mivote_beta_db"
                or database.get("USER") != "mivote_beta_user" or database.get("HOST") != "127.0.0.1"
                or settings.MIVOTE_PRESENTER_SIGNUP_OPEN):
            raise CommandError("Convites exigem Beta privada e banco exclusivo")
        email = options["email"].strip().lower()
        try:
            validate_email(email)
        except ValidationError as exc:
            raise CommandError("E-mail inválido") from exc
        User = get_user_model()
        if User.objects.filter(email__iexact=email).exists():
            raise CommandError("Conta já existente; nenhum dado foi alterado")
        password = getpass("Senha inicial do convidado: ")
        if password != getpass("Repita a senha: "):
            raise CommandError("Senhas não coincidem")
        validate_password(password)
        with transaction.atomic():
            user = User.objects.create_user(email=email, password=password)
            address = EmailAddress.objects.create(user=user, email=email, verified=False, primary=True)
        request = RequestFactory().get("/", secure=True, HTTP_HOST=settings.ALLOWED_HOSTS[0])
        try:
            address.send_confirmation(request)
        except Exception as exc:
            raise CommandError("Conta criada, mas o envio da confirmação falhou; use o reenvio de confirmação após corrigir SMTP") from exc
        self.stdout.write(self.style.SUCCESS("Apresentador convidado criado; confirmação enviada e obrigatória antes do workspace"))
