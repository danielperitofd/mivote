from django.core.management.base import BaseCommand
from django.db import transaction

from apps.billing.models import Plan


class Command(BaseCommand):
    help = "Cria o catálogo mínimo, sem preços ou limites comerciais."

    @transaction.atomic
    def handle(self, *args, **options):
        for code, name, published in (
            ("free", "Free", True),
            ("pro", "Pro", False),
            ("premium", "Premium", False),
        ):
            Plan.objects.get_or_create(
                code=code, defaults={"name": name, "is_published": published},
            )
        self.stdout.write(self.style.SUCCESS("Catálogo mínimo disponível"))
