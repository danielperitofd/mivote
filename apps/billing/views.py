from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

from apps.presentations.access import active_tenant
from apps.presentations.models import Presentation
from .entitlements import entitlement, quota_status
from .models import Plan


@login_required
@require_GET
def my_plan(request):
    if not request.session.get("active_tenant_id"):
        return redirect("workspace")
    tenant = active_tenant(request)
    used = Presentation.objects.filter(tenant=tenant).count()
    quota = quota_status(tenant, "presentation_count", used)
    features = [
        {"code": item.feature.code, "name": item.feature.name, "implemented": item.feature.is_implemented,
         "limit": item.limit, "source": "plan"}
        for item in tenant.plan.features.select_related("feature").filter(enabled=True).order_by("feature__name")
    ] if tenant.plan_id else []
    grants = list(tenant.feature_grants.select_related("feature").order_by("feature__name"))
    for grant in grants:
        features = [item for item in features if item["code"] != grant.feature.code]
        if grant.enabled:
            features.append({"code": grant.feature.code, "name": grant.feature.name, "implemented": grant.feature.is_implemented,
                             "limit": grant.limit, "source": "grant"})
    plans = Plan.objects.filter(is_active=True).prefetch_related("prices").order_by("display_order", "pk")
    return render(request, "billing/my_plan.html", {
        "tenant": tenant, "plan": tenant.plan, "quota": quota,
        "question_quota": entitlement(tenant, "questions_per_presentation"),
        "participant_quota": entitlement(tenant, "participants_per_session"),
        "features": features, "grants": grants, "plans": plans,
        "breadcrumb": "Meu plano", "nav_active": "plan",
    })
