from django.db import models
from django.db.models import Q


class Plan(models.Model):
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)


class Feature(models.Model):
    code = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=120)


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
