"""Server-side feature access with an explicit tenant override."""
from .models import PlanFeature, TenantFeatureGrant


def feature_limit(tenant, code):
    grant = TenantFeatureGrant.objects.filter(tenant=tenant, feature__code=code).first()
    if grant is not None:
        return (grant.enabled, grant.limit)
    plan_feature = PlanFeature.objects.filter(plan_id=tenant.plan_id, feature__code=code).first()
    return (plan_feature.enabled, plan_feature.limit) if plan_feature else (False, None)
