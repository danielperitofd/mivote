"""Server-side feature access with an explicit tenant override."""
from django.core.exceptions import ValidationError
from django.conf import settings

from .models import PlanFeature, TenantFeatureGrant


def feature_limit(tenant, code):
    grant = TenantFeatureGrant.objects.filter(tenant=tenant, feature__code=code).first()
    if grant is not None:
        return (grant.enabled, grant.limit)
    plan_feature = PlanFeature.objects.filter(plan_id=tenant.plan_id, feature__code=code).first()
    return (plan_feature.enabled, plan_feature.limit) if plan_feature else (False, None)


def entitlement(tenant, code):
    """Resolved commercial authorization; a grant also overrides explicit denial."""
    grant = TenantFeatureGrant.objects.select_related("feature").filter(tenant=tenant, feature__code=code).first()
    if grant is not None:
        return {"enabled": grant.enabled, "limit": grant.limit, "source": "grant", "implemented": grant.feature.is_implemented}
    row = PlanFeature.objects.select_related("feature").filter(plan_id=tenant.plan_id, feature__code=code).first()
    if row is not None:
        return {"enabled": row.enabled, "limit": row.limit, "source": "plan", "implemented": row.feature.is_implemented}
    return {"enabled": False, "limit": None, "source": "unconfigured", "implemented": False}


def quota_status(tenant, code, used):
    resolved = entitlement(tenant, code)
    limit = resolved["limit"] if resolved["enabled"] else 0
    return {**resolved, "used": used, "remaining": None if limit is None else max(0, limit - used),
            "over_limit": limit is not None and used > limit,
            "near_limit": limit is not None and limit > 0 and used >= limit * 0.8}


def enforce_quota(tenant, code, used, *, increase=1):
    status = quota_status(tenant, code, used)
    if status["source"] == "unconfigured":
        if getattr(tenant.plan, "code", "") == "enterprise" or getattr(settings, "MIVOTE_REQUIRE_COMMERCIAL_CATALOG", True):
            raise ValidationError("Catálogo comercial incompleto para este workspace. Procure o suporte.")
        return status  # Apenas fixtures de teste antigas, explicitamente configuradas.
    if not status["enabled"] or (status["limit"] is not None and used + increase > status["limit"]):
        raise ValidationError("Limite do seu plano atingido. Gerencie o conteúdo existente ou conheça outros planos.")
    return status
