from django.db import models
from django.db.models import Q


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
