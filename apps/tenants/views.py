from allauth.account.models import EmailAddress
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.db.models import Count
from django.views.decorators.http import require_POST

from .access import tenant_for_user
from .models import Membership
from .services import provision_personal_tenant
from apps.presentations.models import Presentation, Question
from apps.live_sessions.models import LiveSession, Participant, Response
from apps.accounts.models import CustomerProfile
from apps.billing.entitlements import feature_limit


def _eligible(user):
    return user.is_active and not user.is_staff and not user.is_superuser and EmailAddress.objects.filter(
        user=user, email__iexact=user.email, verified=True,
    ).exists()


@login_required
def workspace(request):
    if not request.user.is_active:
        raise PermissionDenied
    if _eligible(request.user):
        try:
            provision_personal_tenant(request.user)
        except PermissionDenied:
            pass
        profile = CustomerProfile.objects.filter(user=request.user).first()
        if profile and not profile.completed_at and not profile.paused_at:
            return redirect("onboarding")
    candidate_memberships = Membership.objects.select_related("tenant", "tenant__plan").filter(
        user=request.user, is_active=True, tenant__is_active=True,
    ).order_by("tenant__created_at")
    memberships = []
    for membership in candidate_memberships:
        try:
            tenant_for_user(request.user, membership.tenant_id)
        except Http404:
            continue
        memberships.append(membership)
    active_id = request.session.get("active_tenant_id")
    active = next((item for item in memberships if str(item.tenant_id) == active_id), None)
    if active is None and memberships:
        active = memberships[0]
        request.session["active_tenant_id"] = str(active.tenant_id)
    presentation_count = 0
    question_count = 0
    live_count = 0
    participant_count = 0
    response_count = 0
    recent = []
    if active:
        rows = Presentation.objects.filter(tenant=active.tenant)
        presentation_count = rows.count()
        question_count = Question.objects.filter(presentation__tenant=active.tenant).count()
        live_count = LiveSession.objects.filter(tenant=active.tenant, state__in=["lobby", "open", "closed", "results"]).count()
        participant_count = Participant.objects.filter(session__tenant=active.tenant).count()
        response_count = Response.objects.filter(session__tenant=active.tenant).count()
        recent = list(rows.annotate(question_count=Count("questions")).order_by("-updated_at")[:5])
    return render(request, "tenants/workspace.html", {
        "memberships": memberships, "active": active,
        "first_access": not memberships,
        "presentation_count": presentation_count, "question_count": question_count,
        "live_count": live_count, "participant_count": participant_count, "response_count": response_count,
        "recent_presentations": recent,
        "can_edit": bool(active and active.role in (Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.PRESENTER)),
        "can_import": bool(active and feature_limit(active.tenant, "bulk_question_import")[0]),
        "welcome": bool(active and presentation_count == 0),
        "customer_profile": CustomerProfile.objects.filter(user=request.user).first(),
    })


@login_required
@require_POST
def select_tenant(request):
    tenant = tenant_for_user(request.user, request.POST.get("tenant_id"))
    request.session["active_tenant_id"] = str(tenant.pk)
    return redirect("workspace")
