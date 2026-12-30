from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

from apps.presentations.access import active_tenant
from apps.presentations.models import Presentation
from .entitlements import entitlement, quota_status
from .models import Plan, BillingSubscription, BillingInvoice, StripePriceReference
from django.conf import settings
from apps.tenants.models import Membership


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
    plans = Plan.objects.filter(is_active=True).prefetch_related("prices", "features__feature").order_by("display_order", "pk")
    billing_enabled = settings.MIVOTE_STRIPE_ENABLED
    can_manage_billing = Membership.objects.filter(tenant=tenant, user=request.user, is_active=True,
        role__in=[Membership.Role.OWNER, Membership.Role.ADMIN]).exists()
    subscriptions = BillingSubscription.objects.none()
    invoices = BillingInvoice.objects.none()
    if can_manage_billing:
        subscriptions = BillingSubscription.objects.filter(tenant=tenant).select_related(
            "price_reference__local_price__plan", "customer").order_by("-created_at")[:10]
        invoices = BillingInvoice.objects.filter(subscription__tenant=tenant).select_related(
            "subscription__customer").prefetch_related("payments").order_by("-pk")[:10]
    payment_options = StripePriceReference.objects.none()
    if billing_enabled and can_manage_billing:
        payment_options = StripePriceReference.objects.select_related("local_price__plan").filter(
            environment=settings.MIVOTE_STRIPE_ENVIRONMENT, is_current=True,
            local_price__is_active=True, local_price__plan__is_active=True,
            local_price__plan__is_published=True).exclude(local_price__plan__code__in=["free", "enterprise"])
    return render(request, "billing/my_plan.html", {
        "tenant": tenant, "plan": tenant.plan, "quota": quota,
        "question_quota": entitlement(tenant, "questions_per_presentation"),
        "participant_quota": entitlement(tenant, "participants_per_session"),
        "features": features, "grants": grants, "plans": plans,
        "billing_enabled": billing_enabled, "payment_options": payment_options,
        "can_manage_billing": can_manage_billing,
        "subscriptions": subscriptions, "invoices": invoices,
        "has_open_subscription": can_manage_billing and BillingSubscription.objects.filter(
            tenant=tenant, status__in=["active", "trialing", "past_due", "unpaid", "incomplete", "paused"]).exists(),
        "has_billing_customer": can_manage_billing and tenant.billing_customers.filter(environment=settings.MIVOTE_STRIPE_ENVIRONMENT).exists(),
        "breadcrumb": "Meu plano", "nav_active": "plan",
    })
