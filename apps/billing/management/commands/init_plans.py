from django.core.management.base import BaseCommand
from django.db import transaction

from apps.billing.models import Plan, Feature, PlanFeature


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
        feature, _ = Feature.objects.get_or_create(code="bulk_question_import", defaults={"name": "MiVote Express"})
        premium = Plan.objects.get(code="premium")
        PlanFeature.objects.update_or_create(plan=premium, feature=feature, defaults={"enabled": True, "limit": 100})
        self.stdout.write(self.style.SUCCESS("Catálogo mínimo disponível"))
