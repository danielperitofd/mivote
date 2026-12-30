"""Read-only executive indicators and narrowly scoped audited CEO actions."""
from datetime import datetime, timedelta, time
from functools import wraps

from allauth.account.models import EmailAddress
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.db.models import Exists, OuterRef
from django.db.models.functions import TruncDate
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from django.core.paginator import Paginator

from apps.accounts.models import CustomerProfile
from apps.core.health import operational_snapshot
from apps.core.observability import counters
from apps.live_sessions.models import LiveSession, Participant, Response
from apps.presentations.models import Presentation, Question, ImportReceipt
from apps.tenants.models import Tenant, Membership
from .ceo_forms import (ReasonForm, TenantPlanForm, TenantStateForm, PlanForm, PriceForm,
                        PlanFeatureForm, AddPlanFeatureForm, GrantForm, SocialProofForm)
from .ceo_services import (change_tenant, change_plan, change_price, change_plan_feature, add_plan_feature,
                           change_grant, save_social_proof, set_social_proof_state)
from .entitlements import entitlement, quota_status
from .models import CommercialAudit, Feature, Plan, PlanFeature, PlanPrice, SocialProof, TenantFeatureGrant, BillingEvent
from .finance import financial_snapshot
from django.conf import settings


def ceo_required(view):
    @login_required
    @wraps(view)
    def guarded(request, *args, **kwargs):
        user = request.user
        if not (user.is_active and user.is_staff and user.is_superuser):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return guarded


def _period(request):
    today = timezone.localdate()
    period = request.GET.get("period", "30")
    if period in {"7", "30", "90"}:
        start, end = today - timedelta(days=int(period) - 1), today
    elif period == "custom":
        try:
            start = datetime.strptime(request.GET["start"], "%Y-%m-%d").date()
            end = datetime.strptime(request.GET["end"], "%Y-%m-%d").date()
        except (KeyError, ValueError) as exc:
            raise ValidationError("Informe datas válidas no formato AAAA-MM-DD.") from exc
        if start > end or end > today or (end - start).days > 365:
            raise ValidationError("O intervalo deve ter até 366 dias e terminar até hoje.")
    else:
        raise ValidationError("Selecione 7, 30 ou 90 dias, ou um intervalo personalizado.")
    lower = timezone.make_aware(datetime.combine(start, time.min))
    upper = timezone.make_aware(datetime.combine(end + timedelta(days=1), time.min))
    return period, start, end, lower, upper


def _series(queryset, field, lower, upper):
    points = list(queryset.filter(**{f"{field}__gte": lower, f"{field}__lt": upper})
                .annotate(day=TruncDate(field)).values("day").annotate(total=Count("pk"))
                .order_by("day"))
    peak = max((point["total"] for point in points), default=0)
    for point in points:
        point["bar"] = max(4, round(point["total"] * 100 / peak)) if peak else 0
    return points


@ceo_required
@require_GET
def dashboard(request):
    try:
        period, start, end, lower, upper = _period(request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
        return redirect("ceo_placeholder")
    User = get_user_model()
    users = User.objects.all()
    sessions = LiveSession.objects.all()
    metrics = {
        "users": users.count(), "verified": EmailAddress.objects.filter(verified=True).values("user_id").distinct().count(),
        "active_users": users.filter(is_active=True).count(), "inactive_users": users.filter(is_active=False).count(),
        "new_users": users.filter(date_joined__gte=lower, date_joined__lt=upper).count(),
        "onboarded": CustomerProfile.objects.filter(completed_at__isnull=False).count(),
        "workspaces": Tenant.objects.filter(is_active=True).count(),
        "presentations": Presentation.objects.count(), "quizzes": Presentation.objects.filter(kind="quiz").count(),
        "surveys": Presentation.objects.filter(kind="opinion").count(),
        "sessions": sessions.count(),
        "open_sessions": sessions.filter(state__in=["lobby", "open", "closed", "results", "correction", "podium"]).count(),
        "registrations": Participant.objects.count(), "responses": Response.objects.count(),
        "express_imports": ImportReceipt.objects.count(),
        "premium_grants": TenantFeatureGrant.objects.filter(enabled=True, feature__is_implemented=True).count(),
    }
    series = {"users": _series(users, "date_joined", lower, upper),
              "workspaces": _series(Tenant.objects.all(), "created_at", lower, upper),
              "presentations": _series(Presentation.objects.all(), "created_at", lower, upper),
              "sessions": _series(sessions, "created_at", lower, upper),
              "registrations": _series(Participant.objects.all(), "joined_at", lower, upper),
              "responses": _series(Response.objects.all(), "created_at", lower, upper)}
    purposes = list(CustomerProfile.objects.exclude(purpose="").values("purpose").annotate(total=Count("pk")).order_by("purpose"))
    purpose_labels = dict(CustomerProfile.Purpose.choices)
    for row in purposes:
        row["label"] = purpose_labels.get(row["purpose"], row["purpose"])
    return render(request, "ceo/dashboard.html", {
        "metrics": metrics, "series": series, "period": period, "start": start, "end": end,
        "plans": list(Tenant.objects.values("plan__name").annotate(total=Count("pk")).order_by("plan__name")),
        "purposes": purposes,
        "nav_active": "dashboard",
    })


@ceo_required
@require_GET
def clients(request):
    query = request.GET.get("q", "").strip()[:120]
    plan = request.GET.get("plan", "")
    state = request.GET.get("state", "")
    rows = Tenant.objects.select_related("plan", "personal_owner").annotate(
        presentation_total=Count("presentations", distinct=True),
        member_total=Count("memberships", distinct=True)).order_by("-created_at")
    if query:
        rows = rows.filter(Q(name__icontains=query) | Q(slug__icontains=query) |
                           Q(personal_owner__email__icontains=query))
    if plan:
        rows = rows.filter(plan__code=plan)
    if state in {"active", "inactive"}:
        rows = rows.filter(is_active=state == "active")
    return render(request, "ceo/clients.html", {"rows": Paginator(rows, 25).get_page(request.GET.get("page")),
                  "plans": Plan.objects.order_by("display_order"), "query": query, "selected_plan": plan,
                  "state": state, "nav_active": "clients"})


@ceo_required
@require_GET
def users(request):
    query = request.GET.get("q", "").strip()[:120]
    rows = get_user_model().objects.annotate(
        email_verified=Exists(EmailAddress.objects.filter(user_id=OuterRef("pk"), verified=True)),
        workspace_total=Count("memberships__tenant", distinct=True)).order_by("-date_joined")
    if query:
        rows = rows.filter(Q(email__icontains=query) | Q(first_name__icontains=query) | Q(last_name__icontains=query))
    return render(request, "ceo/users.html", {"rows": Paginator(rows, 25).get_page(request.GET.get("page")),
                  "query": query, "nav_active": "users"})


@ceo_required
@require_GET
def client_detail(request, tenant_id):
    tenant = get_object_or_404(Tenant.objects.select_related("plan", "personal_owner"), pk=tenant_id)
    members = (Membership.objects.filter(tenant=tenant).select_related("user", "user__customer_profile")
               .annotate(email_verified=Exists(EmailAddress.objects.filter(user_id=OuterRef("user_id"), verified=True)))
               .order_by("created_at")[:30])
    grants = TenantFeatureGrant.objects.filter(tenant=tenant).select_related("feature")
    used = Presentation.objects.filter(tenant=tenant).count()
    return render(request, "ceo/client_detail.html", {"tenant": tenant, "members": members, "grants": grants,
        "presentation_quota": quota_status(tenant, "presentation_count", used),
        "question_quota": entitlement(tenant, "questions_per_presentation"),
        "participant_quota": entitlement(tenant, "participants_per_session"),
        "sessions_count": LiveSession.objects.filter(tenant=tenant).count(),
        "responses_count": Response.objects.filter(session__tenant=tenant).count(),
        "features": Feature.objects.order_by("name"), "plans": Plan.objects.filter(is_active=True).order_by("display_order"),
        "plan_form": TenantPlanForm(initial={"plan": tenant.plan_id}),
        "state_form": TenantStateForm(initial={"is_active": tenant.is_active}),
        "nav_active": "clients"})


@ceo_required
@require_POST
def client_change(request, tenant_id):
    get_object_or_404(Tenant, pk=tenant_id)
    if request.POST.get("confirm") != "yes":
        messages.error(request, "Confirme a operação administrativa.")
        return redirect("ceo_client_detail", tenant_id=tenant_id)
    action = request.POST.get("action")
    form = TenantPlanForm(request.POST) if action == "plan" else TenantStateForm(request.POST) if action == "state" else None
    if form is None or not form.is_valid():
        messages.error(request, "Revise os dados e informe uma justificativa de pelo menos oito caracteres.")
        return redirect("ceo_client_detail", tenant_id=tenant_id)
    if action == "plan":
        change_tenant(request.user, tenant_id, plan=form.cleaned_data["plan"], justification=form.cleaned_data["justification"])
    else:
        change_tenant(request.user, tenant_id, is_active=form.cleaned_data["is_active"], justification=form.cleaned_data["justification"])
    messages.success(request, "Workspace atualizado e auditado.")
    return redirect("ceo_client_detail", tenant_id=tenant_id)


@ceo_required
@require_POST
def grant_change(request, tenant_id, feature_id):
    get_object_or_404(Tenant, pk=tenant_id)
    get_object_or_404(Feature, pk=feature_id)
    form = GrantForm(request.POST)
    if request.POST.get("confirm") != "yes" or not form.is_valid():
        messages.error(request, "Confirme a concessão e revise os valores.")
    else:
        try:
            change_grant(request.user, tenant_id, feature_id, **form.cleaned_data)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            messages.success(request, "Concessão atualizada e auditada.")
    return redirect("ceo_client_detail", tenant_id=tenant_id)


@ceo_required
@require_GET
def catalog(request):
    return render(request, "ceo/catalog.html", {"plans": Plan.objects.prefetch_related("prices", "features__feature").order_by("display_order"),
                  "nav_active": "catalog"})


@ceo_required
@require_GET
def plan_detail(request, plan_id):
    plan = get_object_or_404(Plan, pk=plan_id)
    return render(request, "ceo/plan_detail.html", {"plan": plan, "form": PlanForm(instance=plan),
        "add_feature_form": AddPlanFeatureForm(),
        "prices": PlanPrice.objects.filter(plan=plan).order_by("currency", "period"),
        "features": PlanFeature.objects.filter(plan=plan).select_related("feature").order_by("feature__name"),
        "nav_active": "catalog"})


@ceo_required
@require_POST
def catalog_change(request, kind, row_id):
    mapping = {"plan": (Plan, PlanForm, change_plan), "price": (PlanPrice, PriceForm, change_price),
               "feature": (PlanFeature, PlanFeatureForm, change_plan_feature)}
    if kind not in mapping:
        raise Http404
    model, form_type, service = mapping[kind]
    row = get_object_or_404(model, pk=row_id)
    plan_id = row.pk if kind == "plan" else row.plan_id
    form = form_type(request.POST, instance=row)
    if request.POST.get("confirm") != "yes" or not form.is_valid():
        messages.error(request, "Confirme a alteração e revise os campos e a justificativa.")
    else:
        try:
            values = {key: form.cleaned_data[key] for key in form.Meta.fields}
            service(request.user, row.pk, values, form.cleaned_data["justification"])
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, "Catálogo atualizado e auditado.")
    return redirect("ceo_plan_detail", plan_id=plan_id)


@ceo_required
@require_POST
def catalog_add_feature(request, plan_id):
    get_object_or_404(Plan, pk=plan_id)
    form = AddPlanFeatureForm(request.POST)
    if request.POST.get("confirm") != "yes" or not form.is_valid():
        messages.error(request, "Confirme a associação e revise os dados.")
    else:
        try:
            add_plan_feature(request.user, plan_id, **form.cleaned_data)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, "Funcionalidade associada e auditada.")
    return redirect("ceo_plan_detail", plan_id=plan_id)


@ceo_required
@require_GET
def finance(request):
    try:
        period, start, end, lower, upper = _period(request)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
        return redirect("ceo_finance")
    return render(request, "ceo/finance.html", {"plans": Plan.objects.prefetch_related("prices").order_by("display_order"),
                  "distribution": Tenant.objects.values("plan__name").annotate(total=Count("pk")).order_by("plan__name"),
                  "financial": financial_snapshot(paid_from=lower, paid_until=upper),
                  "period": period, "start": start, "end": end,
                  "payment_reviews": BillingEvent.objects.filter(status="review").count(),
                  "payment_events": BillingEvent.objects.order_by("-received_at")[:20],
                  "billing_enabled": settings.MIVOTE_STRIPE_ENABLED,
                  "nav_active": "finance"})


@ceo_required
@require_GET
def operations(request):
    return render(request, "ceo/operations.html", {"snapshot": operational_snapshot(), "events": counters(),
                  "nav_active": "operations"})


@ceo_required
@require_GET
def audit(request):
    return render(request, "ceo/audit.html", {"rows": Paginator(
        CommercialAudit.objects.select_related("actor").order_by("-created_at"), 30).get_page(request.GET.get("page")),
        "nav_active": "audit"})


@ceo_required
@require_GET
def social(request):
    return render(request, "ceo/social.html", {"rows": Paginator(
        SocialProof.objects.select_related("tenant").order_by("display_order", "public_name"), 25).get_page(request.GET.get("page")),
        "form": SocialProofForm(), "nav_active": "social"})


@ceo_required
@require_POST
def social_create(request):
    form = SocialProofForm(request.POST, request.FILES)
    if request.POST.get("confirm") != "yes" or not form.is_valid():
        messages.error(request, "Revise candidatura, logomarca, autorização e justificativa.")
        return render(request, "ceo/social.html", {"rows": Paginator(SocialProof.objects.select_related("tenant").order_by("pk"), 25).get_page(1),
                      "form": form, "nav_active": "social"}, status=400)
    save_social_proof(request.user, form)
    messages.success(request, "Candidatura registrada. A marca ainda não está pública.")
    return redirect("ceo_social")


@ceo_required
@require_POST
def social_change(request, proof_id):
    get_object_or_404(SocialProof, pk=proof_id)
    form = ReasonForm(request.POST)
    if request.POST.get("confirm") != "yes" or not form.is_valid():
        messages.error(request, "Confirme e justifique a alteração.")
    else:
        try:
            set_social_proof_state(request.user, proof_id, request.POST.get("action"), form.cleaned_data["justification"])
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            messages.success(request, "Estado da instituição atualizado e auditado.")
    return redirect("ceo_social")


@require_GET
def social_logo(request, proof_id):
    row = get_object_or_404(SocialProof, pk=proof_id, status=SocialProof.Status.APPROVED,
                            is_visible=True, authorized=True, authorized_at__isnull=False,
                            approved_at__isnull=False, approved_by__isnull=False)
    if not row.is_public:
        raise Http404
    response = HttpResponse(bytes(row.logo_data), content_type=row.logo_mime)
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response["Pragma"] = "no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def public_social_proofs():
    """Only authorized, approved, visible institutions; no private presentation data."""
    return SocialProof.objects.filter(status=SocialProof.Status.APPROVED, is_visible=True,
                                      authorized=True, authorized_at__isnull=False,
                                      approved_at__isnull=False, approved_by__isnull=False,
                                      logo_processed=True, logo_mime="image/png").exclude(
        authorization_reference="").exclude(logo_data=b"").defer("logo_data").order_by("display_order", "public_name")
