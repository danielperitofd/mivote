"""Retry verified failed events and refresh subscriptions without database locks during API calls."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.billing import stripe_gateway
from apps.billing.models import BillingEvent, BillingSubscription, CheckoutAttempt
from apps.billing.payment_services import process_event, reconcile_subscription, reconcile_checkout, expire_paid_terms, field


class Command(BaseCommand):
    help = "Expira vigências locais; com Stripe habilitada, concilia eventos, assinaturas e checkouts."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = options["limit"]
        if not 1 <= limit <= 1000:
            raise CommandError("Informe um limite entre 1 e 1000.")
        expired = expire_paid_terms(limit=limit)
        if not settings.MIVOTE_STRIPE_ENABLED:
            self.stdout.write(f"Stripe desabilitada; {expired} vigência(s) expirada(s) localmente. Nenhuma chamada externa.")
            return
        errors = 0
        for event_id in BillingEvent.objects.filter(environment=settings.MIVOTE_STRIPE_ENVIRONMENT,
                status="failed").order_by("received_at").values_list("external_id", flat=True)[:limit]:
            try:
                process_event(stripe_gateway.retrieve_event(event_id))
            except Exception:
                errors += 1
        for external_id in BillingSubscription.objects.filter(customer__environment=settings.MIVOTE_STRIPE_ENVIRONMENT,
                status__in=["active", "past_due", "unpaid", "canceled"]).order_by("pk").values_list("external_id", flat=True)[:limit]:
            try:
                reconcile_subscription(stripe_gateway.retrieve_subscription(external_id))
            except Exception:
                errors += 1
        for attempt in CheckoutAttempt.objects.filter(environment=settings.MIVOTE_STRIPE_ENVIRONMENT,
                status="open").exclude(external_session_id="").order_by("created_at")[:limit]:
            try:
                remote = stripe_gateway.retrieve_checkout(attempt.external_session_id)
                if field(remote, "status") in {"expired", "complete"}:
                    reconcile_checkout(attempt, remote, "expired" if field(remote, "status") == "expired" else "completed")
            except Exception:
                errors += 1
        if errors:
            raise CommandError(f"Conciliação incompleta: {errors} item(ns) falharam; eventos permanecem recuperáveis.")
        self.stdout.write(f"Conciliação concluída; {expired} vigência(s) expirada(s) localmente.")
