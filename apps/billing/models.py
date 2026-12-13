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
    created_at = models.DateTimeField(auto_now_add=True)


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
