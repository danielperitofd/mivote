"""Financial aggregates from reconciled records; never infer revenue from plan assignments."""
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Count, Sum, Q
from django.utils import timezone

from .models import BillingInvoice, BillingSubscription


def financial_snapshot(*, paid_from=None, paid_until=None):
    """Current contracts and paid invoices; date bounds affect only receipts."""
    result = {}
    now = timezone.now()
    for environment in ("test", "live"):
        result[environment] = {}
        for currency in ("BRL", "USD"):
            active = BillingSubscription.objects.filter(
                customer__environment=environment, price_reference__currency=currency,
                status="active", paid_through__gt=now).select_related("price_reference")
            mrr = Decimal("0")
            for subscription in active.iterator():
                amount = subscription.price_reference.amount
                mrr += amount / Decimal(12) if subscription.price_reference.period == "year" else amount
            paid_invoices = BillingInvoice.objects.filter(
                subscription__customer__environment=environment, currency=currency, status="paid")
            if paid_from is not None:
                paid_invoices = paid_invoices.filter(paid_at__gte=paid_from)
            if paid_until is not None:
                paid_invoices = paid_invoices.filter(paid_at__lt=paid_until)
            aggregate = paid_invoices.aggregate(total=Sum("amount_paid_minor"), invoices=Count("pk"))
            received_minor = aggregate["total"] or 0
            invoice_count = aggregate["invoices"] or 0
            result[environment][currency] = {
                "active": active.count(),
                "mrr": mrr.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                "arr": (mrr * 12).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                "received": (Decimal(received_minor) / 100).quantize(Decimal("0.01")),
                "average_ticket": (Decimal(received_minor) / 100 / invoice_count).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP) if invoice_count else None,
                "pending": BillingInvoice.objects.filter(subscription__customer__environment=environment,
                    currency=currency, status="open").count(),
                "delinquent": BillingSubscription.objects.filter(customer__environment=environment,
                    price_reference__currency=currency, status__in=["past_due", "unpaid"]
                    ).filter(Q(paid_through__lte=now) | Q(paid_through__isnull=True)).count(),
                "canceled": BillingSubscription.objects.filter(customer__environment=environment,
                    price_reference__currency=currency, status="canceled").count(),
                "by_plan": list(active.values("price_reference__local_price__plan__name")
                    .annotate(total=Count("pk")).order_by("price_reference__local_price__plan__name")),
            }
    return result
