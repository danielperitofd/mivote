from django.db import models
from django.db.models import Q
import uuid
from decimal import Decimal


class Plan(models.Model):
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    is_published = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    description = models.CharField(max_length=240, blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class PlanPrice(models.Model):
    class Currency(models.TextChoices):
        BRL = "BRL", "BRL"
        USD = "USD", "USD"

    class Period(models.TextChoices):
        MONTH = "month", "Mensal"
        YEAR = "year", "Anual"

    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="prices")
    currency = models.CharField(max_length=3, choices=Currency.choices)
    period = models.CharField(max_length=5, choices=Period.choices)
    amount = models.DecimalField(max_digits=9, decimal_places=2)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["plan", "currency", "period"], name="unique_plan_currency_period"),
            models.CheckConstraint(condition=Q(amount__gte=0), name="plan_price_nonnegative"),
        ]


class Feature(models.Model):
    code = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=120)
    is_implemented = models.BooleanField(default=False)


class CommercialAudit(models.Model):
    actor = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL)
    model_name = models.CharField(max_length=80)
    object_key = models.CharField(max_length=120)
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
    operation = models.CharField(max_length=40, blank=True)
    justification = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class SocialProof(models.Model):
    """Private institutional candidature; logo bytes are never served directly."""
    class Status(models.TextChoices):
        CANDIDATE = "candidate", "Candidatura"
        REVIEW = "review", "Em revisão"
        APPROVED = "approved", "Aprovada"
        REVOKED = "revoked", "Revogada"

    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.PROTECT, related_name="social_proofs")
    public_name = models.CharField(max_length=120)
    website = models.URLField(blank=True)
    category = models.CharField(max_length=80, blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.CANDIDATE)
    is_visible = models.BooleanField(default=False)
    authorized = models.BooleanField(default=False)
    authorization_reference = models.CharField(max_length=240, blank=True)
    authorized_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL)
    logo_data = models.BinaryField(blank=True, default=bytes)
    logo_mime = models.CharField(max_length=20, blank=True)
    logo_processed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_public(self):
        return (self.status == self.Status.APPROVED and self.is_visible and self.authorized
                and bool(self.authorization_reference) and bool(self.logo_data)
                and self.logo_processed and self.logo_mime == "image/png"
                and self.authorized_at is not None and self.approved_at is not None and self.approved_by_id is not None)


class PlanFeature(models.Model):
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="features")
    feature = models.ForeignKey(Feature, on_delete=models.PROTECT)
    enabled = models.BooleanField(default=False)
    limit = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["plan", "feature"], name="unique_plan_feature"),
            models.CheckConstraint(condition=Q(enabled=True) | Q(limit__isnull=True), name="disabled_feature_has_no_limit"),
        ]


class TenantFeatureGrant(models.Model):
    """Explicit workspace entitlement without changing the shared plan catalogue."""
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.CASCADE, related_name="feature_grants")
    feature = models.ForeignKey(Feature, on_delete=models.PROTECT)
    enabled = models.BooleanField(default=True)
    limit = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "feature"], name="unique_tenant_feature_grant"),
        ]


class StripePriceReference(models.Model):
    """Immutable commercial snapshot for one Stripe environment and price version."""
    local_price = models.ForeignKey(PlanPrice, on_delete=models.PROTECT, related_name="stripe_references")
    environment = models.CharField(max_length=4, choices=[("test", "Test"), ("live", "Live")])
    product_id = models.CharField(max_length=100)
    price_id = models.CharField(max_length=100)
    currency = models.CharField(max_length=3)
    period = models.CharField(max_length=5)
    amount = models.DecimalField(max_digits=9, decimal_places=2)
    is_current = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.local_price_id:
            local = self.local_price
            if self._state.adding and (self.currency != local.currency or self.period != local.period or self.amount != local.amount):
                raise ValidationError("A referência deve refletir moeda, período e valor atuais do catálogo.")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["environment", "price_id"], name="unique_stripe_price_environment"),
            models.UniqueConstraint(fields=["local_price", "environment"], condition=Q(is_current=True), name="one_current_stripe_reference"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="stripe_reference_positive_amount"),
        ]


class BillingCustomer(models.Model):
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.PROTECT, related_name="billing_customers")
    environment = models.CharField(max_length=4, choices=[("test", "Test"), ("live", "Live")])
    external_id = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "environment"], name="one_billing_customer_per_environment"),
            models.UniqueConstraint(fields=["environment", "external_id"], name="unique_billing_customer_external"),
        ]


class BillingSubscription(models.Model):
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.PROTECT, related_name="billing_subscriptions")
    customer = models.ForeignKey(BillingCustomer, on_delete=models.PROTECT)
    price_reference = models.ForeignKey(StripePriceReference, on_delete=models.PROTECT)
    external_id = models.CharField(max_length=100, unique=True)
    status = models.CharField(max_length=32)
    current_period_start = models.DateTimeField(null=True, blank=True)
    current_period_end = models.DateTimeField(null=True, blank=True)
    paid_through = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)
    last_reconciled_at = models.DateTimeField(null=True, blank=True)
    prior_plan = models.ForeignKey(Plan, null=True, blank=True, on_delete=models.PROTECT, related_name="billing_prior_subscriptions")
    applied_plan = models.ForeignKey(Plan, null=True, blank=True, on_delete=models.PROTECT, related_name="billing_applied_subscriptions")
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def status_label(self):
        return {"active": "Ativa", "incomplete": "Aguardando pagamento",
                "past_due": "Pagamento pendente", "unpaid": "Pagamento não confirmado",
                "canceled": "Cancelada", "incomplete_expired": "Expirada",
                "paused": "Pausada", "trialing": "Em avaliação"}.get(self.status, "Em revisão")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant"], condition=Q(status__in=["active", "trialing", "past_due", "unpaid", "incomplete", "paused"]), name="one_open_billing_subscription"),
        ]


class CheckoutAttempt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.PROTECT)
    user = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    price_reference = models.ForeignKey(StripePriceReference, on_delete=models.PROTECT)
    environment = models.CharField(max_length=4)
    idempotency_key = models.CharField(max_length=100, unique=True)
    external_session_id = models.CharField(max_length=100, blank=True)
    external_subscription_id = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=16, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["environment", "external_session_id"],
            condition=~Q(external_session_id=""), name="unique_checkout_external_session")]


class BillingInvoice(models.Model):
    subscription = models.ForeignKey(BillingSubscription, on_delete=models.PROTECT, related_name="invoices")
    external_id = models.CharField(max_length=100, unique=True)
    currency = models.CharField(max_length=3)
    amount_due_minor = models.BigIntegerField(default=0)
    amount_paid_minor = models.BigIntegerField(default=0)
    status = models.CharField(max_length=32)
    paid_at = models.DateTimeField(null=True, blank=True)

    @property
    def amount_paid(self):
        return Decimal(self.amount_paid_minor) / 100

    @property
    def amount_due(self):
        return Decimal(self.amount_due_minor) / 100

    @property
    def status_label(self):
        return {"paid": "Paga", "open": "Pendente", "void": "Cancelada",
                "uncollectible": "Não recebida", "draft": "Rascunho"}.get(self.status, "Em revisão")


class BillingPayment(models.Model):
    invoice = models.ForeignKey(BillingInvoice, on_delete=models.PROTECT, related_name="payments")
    external_id = models.CharField(max_length=100, unique=True)
    amount_minor = models.BigIntegerField()
    status = models.CharField(max_length=32)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def amount(self):
        return Decimal(self.amount_minor) / 100

    @property
    def status_label(self):
        return {"paid": "Aprovado", "succeeded": "Aprovado", "pending": "Pendente",
                "processing": "Em processamento", "failed": "Recusado",
                "canceled": "Cancelado"}.get(self.status, "Em revisão")


class BillingEvent(models.Model):
    environment = models.CharField(max_length=4)
    external_id = models.CharField(max_length=100)
    event_type = models.CharField(max_length=100)
    object_id = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=16, default="received")
    attempts = models.PositiveSmallIntegerField(default=0)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=40, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["environment", "external_id"], name="unique_billing_event_external")]
