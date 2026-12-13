"""Seed only missing approved catalogue rows; never revise CEO-managed values."""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.billing.models import Feature, Plan, PlanFeature, PlanPrice


PLAN_ROWS = (
    ("free", "Free", "Comece a apresentar e ouvir seu público.", 0, True),
    ("pro", "Pro", "Mais espaço para apresentações profissionais.", 1, False),
    ("premium", "Premium", "Criação ágil e experiências avançadas.", 2, False),
    ("enterprise", "Enterprise", "Licenciamento institucional sob consulta.", 3, False),
)
PRICE_ROWS = {
    "free": (("BRL", "month", "0.00"),),
    "pro": (("BRL", "month", "29.90"), ("BRL", "year", "299.00"), ("USD", "month", "5.99")),
    "premium": (("BRL", "month", "59.90"), ("BRL", "year", "599.00"), ("USD", "month", "10.99")),
}
FEATURES = {
    "presentation_count": ("Apresentações", True),
    "questions_per_presentation": ("Perguntas por apresentação", True),
    "participants_per_session": ("Participantes por sessão", True),
    "history_days": ("Acesso ao histórico em dias", True),
    "quiz": ("Quiz competitivo", True), "survey": ("Enquete", True),
    "smartflow": ("SmartFlow", True), "pin_qr": ("PIN e QR Code", True),
    "ranking": ("Pódio e ranking", True), "basic_results": ("Resultados básicos", True),
    "advanced_reports": ("Relatórios avançados", False),
    "pdf_excel_export": ("Exportação PDF e Excel", False),
    "bulk_question_import": ("MiVote Express", True),
    "prompt_studio": ("Prompt Studio", True),
    "advanced_surveys": ("Pesquisas avançadas", False),
    "custom_colors": ("Personalização de cores", False),
    "custom_logo": ("Logomarca do cliente", False),
    "institutional_management": ("Gestão institucional", False),
    "priority_support": ("Suporte prioritário", False),
}
QUOTAS = {
    "free": (5, 10, 30, 30),
    "pro": (50, 50, 100, 180),
    "premium": (None, 100, 300, 365),
}


class Command(BaseCommand):
    help = "Inicializa apenas itens ausentes do catálogo aprovado, preservando preços e direitos existentes."

    @transaction.atomic
    def handle(self, *args, **options):
        plans = {}
        for code, name, description, order, published in PLAN_ROWS:
            plans[code], _ = Plan.objects.get_or_create(code=code, defaults={
                "name": name, "description": description, "display_order": order,
                "is_published": published,
            })
        for code, rows in PRICE_ROWS.items():
            for currency, period, amount in rows:
                PlanPrice.objects.get_or_create(plan=plans[code], currency=currency, period=period,
                                                defaults={"amount": Decimal(amount)})
        features = {}
        for code, (name, implemented) in FEATURES.items():
            features[code], _ = Feature.objects.get_or_create(code=code, defaults={
                "name": name, "is_implemented": implemented,
            })
        quota_codes = ("presentation_count", "questions_per_presentation", "participants_per_session", "history_days")
        for plan_code, limits in QUOTAS.items():
            plan = plans[plan_code]
            for code, limit in zip(quota_codes, limits):
                PlanFeature.objects.get_or_create(plan=plan, feature=features[code], defaults={"enabled": True, "limit": limit})
            for code in ("quiz", "survey", "smartflow", "pin_qr", "ranking", "basic_results"):
                PlanFeature.objects.get_or_create(plan=plan, feature=features[code], defaults={"enabled": True})
            if plan_code in ("pro", "premium"):
                for code in ("advanced_reports", "pdf_excel_export"):
                    PlanFeature.objects.get_or_create(plan=plan, feature=features[code], defaults={"enabled": True})
            if plan_code == "premium":
                for code in ("bulk_question_import", "prompt_studio", "advanced_surveys", "custom_colors", "custom_logo"):
                    PlanFeature.objects.get_or_create(plan=plan, feature=features[code], defaults={
                        "enabled": True, "limit": 100 if code == "bulk_question_import" else None,
                    })
        self.stdout.write(self.style.SUCCESS("Catálogo aprovado inicializado sem sobrescrever valores existentes"))
