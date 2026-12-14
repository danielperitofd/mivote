"""Financial state is separate from commercial entitlements."""
from decimal import Decimal
from datetime import datetime, timezone as datetime_timezone
from urllib.parse import urlsplit
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.tenants.models import Tenant
from . import stripe_gateway
from .models import (BillingCustomer, BillingEvent, BillingInvoice, BillingPayment,
                     BillingSubscription, CheckoutAttempt, StripePriceReference)


def field(obj, key, default=None):
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)


def validate_reference(reference):
    local = reference.local_price
    if not (reference.is_current and local.is_active and local.plan.is_active and local.plan.is_published
            and local.plan.code not in {"free", "enterprise"}
            and reference.currency == local.currency and reference.period == local.period
            and reference.amount == local.amount and reference.environment == settings.MIVOTE_STRIPE_ENVIRONMENT):
        raise ValidationError("Preço indisponível para contratação.")
    remote = stripe_gateway.retrieve_price(reference.price_id)
    recurring = field(remote, "recurring") or {}
    if not (field(remote, "active") is True
            and field(remote, "livemode") == (reference.environment == "live")
            and field(remote, "product") == reference.product_id
            and str(field(remote, "currency", "")).upper() == reference.currency
            and field(remote, "unit_amount") == int(reference.amount * Decimal(100))
            and field(recurring, "interval") == reference.period):
        raise ValidationError("O preço do fornecedor diverge do catálogo.")


def reserve_checkout(tenant_id, user, reference_id):
    with transaction.atomic():
        tenant = Tenant.objects.select_for_update().get(pk=tenant_id, is_active=True)
        if not tenant.plan_id or tenant.plan.code != "free":
            raise ValidationError("Plano administrado manualmente: solicite orientação antes de contratar.")
        if BillingSubscription.objects.filter(tenant=tenant, status__in=["active", "trialing", "past_due", "unpaid", "incomplete", "paused"]).exists():
            raise ValidationError("Já existe assinatura para este espaço.")
        if BillingSubscription.objects.filter(tenant=tenant, paid_through__gt=timezone.now()).exists():
            raise ValidationError("Ainda existe vigência contratada para este espaço.")
        if CheckoutAttempt.objects.filter(tenant=tenant, environment=settings.MIVOTE_STRIPE_ENVIRONMENT,
                                          status__in=["pending", "open", "uncertain"]).exists():
            raise ValidationError("Uma contratação já está em andamento.")
        for completed in CheckoutAttempt.objects.filter(tenant=tenant, environment=settings.MIVOTE_STRIPE_ENVIRONMENT,
                status="completed").only("external_subscription_id"):
            if not completed.external_subscription_id or not BillingSubscription.objects.filter(
                    tenant=tenant, external_id=completed.external_subscription_id,
                    status__in=["canceled", "incomplete_expired"]).exists():
                raise ValidationError("A contratação anterior ainda está em conciliação.")
        reference = StripePriceReference.objects.select_related("local_price__plan").get(
            pk=reference_id, environment=settings.MIVOTE_STRIPE_ENVIRONMENT, is_current=True)
        local = reference.local_price
        if not (local.is_active and local.plan.is_active and local.plan.is_published
                and local.plan.code not in {"free", "enterprise"} and reference.amount == local.amount
                and reference.currency == local.currency and reference.period == local.period):
            raise ValidationError("Preço indisponível para contratação.")
        return CheckoutAttempt.objects.create(tenant=tenant, user=user, price_reference=reference,
            environment=settings.MIVOTE_STRIPE_ENVIRONMENT, idempotency_key=f"mivote-checkout-{uuid.uuid4()}")


def start_checkout(attempt):
    checkout_requested = False
    try:
        reference = attempt.price_reference
        validate_reference(reference)
        customer = BillingCustomer.objects.filter(tenant=attempt.tenant, environment=attempt.environment).first()
        if customer is None:
            remote = stripe_gateway.create_customer(attempt.tenant,
                idempotency_key=f"mivote-customer-{attempt.environment}-{attempt.tenant_id}")
            if (not str(field(remote, "id", "")).startswith("cus_")
                    or field(remote, "livemode") != (attempt.environment == "live")
                    or field(field(remote, "metadata") or {}, "tenant_id") != str(attempt.tenant_id)):
                raise ValidationError("Cliente financeiro não corresponde ao workspace.")
            with transaction.atomic():
                Tenant.objects.select_for_update().get(pk=attempt.tenant_id)
                customer, _ = BillingCustomer.objects.get_or_create(tenant=attempt.tenant,
                    environment=attempt.environment, defaults={"external_id": field(remote, "id")})
        origin = settings.MIVOTE_STRIPE_RETURN_ORIGIN.rstrip("/")
        checkout_requested = True
        remote_session = stripe_gateway.create_checkout(customer.external_id, reference.price_id,
            attempt.tenant_id, f"{origin}/meu-plano/?checkout=retorno",
            f"{origin}/meu-plano/?checkout=cancelado", idempotency_key=attempt.idempotency_key)
        url = field(remote_session, "url")
        external_id = field(remote_session, "id")
        if not external_id:
            raise ValidationError("Sessão de pagamento sem identificação.")
        parsed = urlsplit(url or "")
        if not (parsed.scheme == "https" and parsed.hostname == "checkout.stripe.com"
                and not parsed.username and not parsed.password):
            raise ValidationError("URL de pagamento inválida.")
        CheckoutAttempt.objects.filter(pk=attempt.pk, status="pending").update(
            external_session_id=external_id, status="open")
        return url
    except Exception:
        CheckoutAttempt.objects.filter(pk=attempt.pk, status="pending").update(
            status="uncertain" if checkout_requested else "failed")
        raise


def record_event(event):
    if not field(event, "id") or not field(event, "type"):
        raise ValidationError("Evento financeiro sem identificação.")
    if field(event, "livemode") != (settings.MIVOTE_STRIPE_ENVIRONMENT == "live"):
        raise ValidationError("Ambiente financeiro incompatível.")
    data = field(field(event, "data") or {}, "object") or {}
    row, created = BillingEvent.objects.get_or_create(
        environment=settings.MIVOTE_STRIPE_ENVIRONMENT, external_id=field(event, "id"),
        defaults={"event_type": field(event, "type"), "object_id": field(data, "id", "")})
    return row, created


def record_verified_event(event):
    """Persist a verified inbox record; processing occurs by a separate reconciler."""
    return record_event(event)[0]


def reconcile_checkout(attempt, obj, status):
    if status not in {"completed", "expired"}:
        raise ValidationError("Estado de checkout inválido.")
    if field(obj, "mode") != "subscription" or field(obj, "status") != ("complete" if status == "completed" else "expired"):
        raise ValidationError("Checkout com modo ou estado inesperado.")
    customer = BillingCustomer.objects.get(tenant=attempt.tenant, environment=attempt.environment)
    if (field(obj, "customer") != customer.external_id
            or field(obj, "client_reference_id") != str(attempt.tenant_id)
            or field(obj, "livemode") != (attempt.environment == "live")):
        raise ValidationError("Checkout não corresponde ao workspace.")
    CheckoutAttempt.objects.filter(pk=attempt.pk).update(
        status=status, external_subscription_id=field(obj, "subscription") or "")


def _date(value):
    return datetime.fromtimestamp(value, tz=datetime_timezone.utc) if value else None


def _subscription_identity(remote):
    customer = BillingCustomer.objects.get(environment=settings.MIVOTE_STRIPE_ENVIRONMENT,
                                            external_id=field(remote, "customer"))
    items = field(field(remote, "items") or {}, "data") or []
    if len(items) != 1:
        raise ValidationError("Assinatura deve conter exatamente um preço.")
    remote_price = field(items[0], "price")
    price_id = field(remote_price, "id", remote_price)
    reference = StripePriceReference.objects.select_related("local_price__plan").get(
        environment=settings.MIVOTE_STRIPE_ENVIRONMENT, price_id=price_id)
    metadata = field(remote, "metadata") or {}
    if (field(metadata, "tenant_id") != str(customer.tenant_id)
            or field(remote, "livemode") != (settings.MIVOTE_STRIPE_ENVIRONMENT == "live")
            or str(field(remote_price, "currency", "")).upper() != reference.currency
            or field(remote_price, "unit_amount") != int(reference.amount * Decimal(100))):
        raise ValidationError("Assinatura não corresponde ao cliente e preço registrados.")
    return customer, reference


def reconcile_subscription(remote, *, paid_through=None):
    """Refresh current Stripe state, then apply payment-authorized commercial state."""
    customer, reference = _subscription_identity(remote)
    if paid_through and not CheckoutAttempt.objects.filter(
            tenant=customer.tenant, environment=customer.environment, status="completed",
            external_subscription_id=field(remote, "id"), price_reference=reference).exists():
        raise RuntimeError("Checkout ainda não conciliado com a assinatura.")
    status = field(remote, "status")
    if status not in {"incomplete", "incomplete_expired", "trialing", "active", "past_due", "unpaid", "canceled", "paused"}:
        raise ValidationError("Estado de assinatura desconhecido.")
    with transaction.atomic():
        tenant = Tenant.objects.select_for_update().get(pk=customer.tenant_id)
        subscription, _ = BillingSubscription.objects.select_for_update().get_or_create(
            customer=customer, external_id=field(remote, "id"),
            defaults={"tenant": tenant, "price_reference": reference, "status": "incomplete"})
        if subscription.tenant_id != tenant.pk or subscription.price_reference_id != reference.pk:
            raise ValidationError("Contrato financeiro divergente.")
        subscription.status = status
        item = (field(field(remote, "items") or {}, "data") or [])[0]
        subscription.current_period_start = _date(field(item, "current_period_start", field(remote, "current_period_start")))
        subscription.current_period_end = _date(field(item, "current_period_end", field(remote, "current_period_end")))
        subscription.cancel_at_period_end = bool(field(remote, "cancel_at_period_end", False))
        subscription.last_reconciled_at = timezone.now()
        if paid_through and (subscription.paid_through is None or paid_through > subscription.paid_through):
            subscription.paid_through = paid_through
        paid_valid = subscription.paid_through and subscription.paid_through > timezone.now()
        if (paid_through and status == "active" and paid_valid and subscription.applied_plan_id is None
                and tenant.plan_id and tenant.plan.code == "free"):
            subscription.prior_plan_id = tenant.plan_id
            subscription.applied_plan_id = reference.local_price.plan_id
            tenant.plan_id = subscription.applied_plan_id
            tenant.save(update_fields=["plan"])
        elif (status in {"canceled", "incomplete_expired"} or (subscription.paid_through and not paid_valid)) and subscription.applied_plan_id:
            if tenant.plan_id == subscription.applied_plan_id:
                tenant.plan_id = subscription.prior_plan_id
                tenant.save(update_fields=["plan"])
            subscription.applied_plan_id = None
        subscription.save()
        return subscription


def expire_paid_terms(*, limit=100):
    """Local, idempotent expiry when no new paid invoice has extended the term."""
    now = timezone.now()
    due = list(BillingSubscription.objects.filter(applied_plan__isnull=False,
        paid_through__lte=now).order_by("pk").values_list("pk", "tenant_id")[:limit])
    expired = 0
    for subscription_id, tenant_id in due:
        with transaction.atomic():
            tenant = Tenant.objects.select_for_update().get(pk=tenant_id)
            subscription = BillingSubscription.objects.select_for_update().get(pk=subscription_id)
            if subscription.applied_plan_id is None or not subscription.paid_through or subscription.paid_through > timezone.now():
                continue
            if tenant.plan_id == subscription.applied_plan_id:
                tenant.plan_id = subscription.prior_plan_id
                tenant.save(update_fields=["plan"])
            subscription.applied_plan_id = None
            subscription.save(update_fields=["applied_plan"])
            expired += 1
    return expired


def process_event(event):
    row, _ = record_event(event)
    if row.status == "processed":
        return row
    event_type = field(event, "type")
    obj = field(field(event, "data") or {}, "object") or {}
    try:
        if event_type.startswith("customer.subscription."):
            remote = stripe_gateway.retrieve_subscription(field(obj, "id"))
            reconcile_subscription(remote)
        elif event_type in {"invoice.paid", "invoice.payment_failed"}:
            invoice = stripe_gateway.retrieve_invoice(field(obj, "id"))
            parent = field(invoice, "parent") or {}
            external_subscription = field(invoice, "subscription") or field(field(parent, "subscription_details") or {}, "subscription")
            if not external_subscription:
                raise ValidationError("Fatura sem assinatura associada.")
            if external_subscription:
                remote = stripe_gateway.retrieve_subscription(external_subscription)
                paid_invoice = field(invoice, "status") == "paid"
                if paid_invoice and field(remote, "status") != "active":
                    raise RuntimeError("Assinatura ainda não ativa para conciliação.")
                customer, reference = _subscription_identity(remote)
                if (str(field(invoice, "currency", "")).upper() != reference.currency
                        or field(invoice, "customer") != customer.external_id
                        or field(invoice, "livemode") != (settings.MIVOTE_STRIPE_ENVIRONMENT == "live")
                        or (event_type == "invoice.paid" and not paid_invoice)
                        or (paid_invoice and (
                            field(invoice, "paid_out_of_band", False)
                            or field(invoice, "collection_method") != "charge_automatically"
                            or field(invoice, "billing_reason") not in {"subscription_create", "subscription_cycle"}
                            or field(invoice, "amount_paid", 0) < int(reference.amount * Decimal(100))))):
                    raise ValidationError("Fatura não corresponde à assinatura.")
                paid_through = None
                if paid_invoice:
                    lines = field(invoice, "lines") or {}
                    line_items = field(lines, "data") or []
                    if field(lines, "has_more", False) or len(line_items) != 1:
                        raise ValidationError("Fatura contém itens não homologados.")
                    line = line_items[0]
                    line_parent = field(field(line, "parent") or {}, "subscription_item_details") or {}
                    price_details = field(field(line, "pricing") or {}, "price_details") or {}
                    if (field(line_parent, "subscription") != external_subscription
                            or field(price_details, "price") != reference.price_id
                            or field(price_details, "product") != reference.product_id
                            or field(line, "quantity") != 1):
                        raise ValidationError("Item da fatura diverge da assinatura.")
                    period = field(line, "period") or {}
                    paid_through = _date(field(period, "end"))
                    remote_item = (field(field(remote, "items") or {}, "data") or [])[0]
                    remote_end = _date(field(remote_item, "current_period_end"))
                    if (not paid_through or paid_through <= timezone.now()
                            or not remote_end or paid_through > remote_end):
                        raise ValidationError("Vigência da fatura inválida.")
                with transaction.atomic():
                    subscription = reconcile_subscription(remote, paid_through=paid_through)
                    existing_invoice = BillingInvoice.objects.select_for_update().filter(external_id=field(obj, "id")).first()
                    if existing_invoice and existing_invoice.subscription_id != subscription.pk:
                        raise ValidationError("Fatura já associada a outra assinatura.")
                    invoice_row, _ = BillingInvoice.objects.update_or_create(external_id=field(obj, "id"), defaults={
                        "subscription": subscription, "currency": subscription.price_reference.currency,
                        "amount_due_minor": field(invoice, "amount_due", 0),
                        "amount_paid_minor": field(invoice, "amount_paid", 0),
                        "status": field(invoice, "status", "unknown"),
                        "paid_at": _date(field(field(invoice, "status_transitions") or {}, "paid_at")) if paid_invoice else None,
                    })
                    for payment in field(field(invoice, "payments") or {}, "data") or []:
                        payment_id = field(payment, "id")
                        if payment_id and field(payment, "status") == "paid":
                            existing_payment = BillingPayment.objects.select_for_update().filter(external_id=payment_id).first()
                            if existing_payment and existing_payment.invoice_id != invoice_row.pk:
                                raise ValidationError("Pagamento associado a outra fatura.")
                            BillingPayment.objects.update_or_create(external_id=payment_id, defaults={
                                "invoice": invoice_row, "amount_minor": field(payment, "amount_paid", 0),
                                "status": "paid"})
        elif event_type in {"checkout.session.completed", "checkout.session.expired"}:
            attempt = CheckoutAttempt.objects.select_related("tenant").get(external_session_id=field(obj, "id"),
                environment=settings.MIVOTE_STRIPE_ENVIRONMENT)
            remote_checkout = stripe_gateway.retrieve_checkout(attempt.external_session_id)
            remote_status = field(remote_checkout, "status")
            if field(remote_checkout, "mode") != "subscription" or remote_status not in {"complete", "expired"}:
                raise RuntimeError("Checkout ainda não terminou no fornecedor.")
            reconcile_checkout(attempt, remote_checkout, "completed" if remote_status == "complete" else "expired")
        elif event_type in {"charge.refunded", "charge.dispute.created"}:
            BillingEvent.objects.filter(pk=row.pk).update(status="review", error_code="refund_or_dispute_review")
            return row
        BillingEvent.objects.filter(pk=row.pk).update(status="processed", processed_at=timezone.now(), error_code="")
    except Exception:
        BillingEvent.objects.filter(pk=row.pk).update(status="failed", attempts=row.attempts + 1, error_code="reconciliation_failed")
        raise
    return row
