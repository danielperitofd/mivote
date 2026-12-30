"""Tenant-scoped analytics UI and read-only exports."""
import uuid
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.cache import cache
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET
from django.utils import timezone

from apps.billing.entitlements import entitlement
from apps.presentations.access import active_tenant
from apps.presentations.models import Presentation

from .access import presenter_session
from .analytics import AnalyticsTooLarge, session_analytics
from .analytics_exports import render_pdf, render_xlsx
from .models import LiveSession


def _allowed(tenant, code):
    feature = entitlement(tenant, code)
    if not (feature["enabled"] and feature["implemented"]):
        raise PermissionDenied


def _uuid(raw):
    try:
        return uuid.UUID(raw)
    except (TypeError, ValueError, AttributeError):
        raise Http404 from None


def _completed(live):
    if live.state != LiveSession.State.FINISHED:
        raise Http404
    return live


def _history_cutoff(tenant):
    history = entitlement(tenant, "history_days")
    if not history["enabled"]:
        raise PermissionDenied
    return timezone.now() - timedelta(days=history["limit"]) if history["limit"] is not None else None


def _report(live):
    try:
        return session_analytics(live)
    except AnalyticsTooLarge:
        return None


def _download_allowed(request, live):
    key = f"analytics:export:{live.tenant_id}:{request.user.pk}"
    try:
        if cache.add(key, 1, 60):
            return True
        return cache.incr(key) <= 6
    except ValueError:
        return cache.add(key, 1, 60)
    except Exception:
        return None  # Cache indisponível: falhar fechado para exportações custosas.


@login_required
@require_GET
def dashboard(request):
    tenant = active_tenant(request, write=True)
    _allowed(tenant, "advanced_reports")
    cutoff = _history_cutoff(tenant)
    presentations = list(Presentation.objects.filter(tenant=tenant).order_by("-updated_at")[:200])
    completed = LiveSession.objects.filter(tenant=tenant, state=LiveSession.State.FINISHED).select_related("presentation")
    if cutoff is not None:
        completed = completed.filter(created_at__gte=cutoff)
    raw_presentation = request.GET.get("presentation")
    raw_session = request.GET.get("session")
    chosen_presentation = None
    chosen_session = None
    if raw_presentation:
        chosen_presentation = get_object_or_404(Presentation, pk=_uuid(raw_presentation), tenant=tenant)
        completed = completed.filter(presentation=chosen_presentation)
    if raw_session:
        candidate = get_object_or_404(LiveSession.objects.filter(tenant=tenant, state=LiveSession.State.FINISHED),
                                      pk=_uuid(raw_session))
        if cutoff is not None and candidate.created_at < cutoff:
            raise Http404
        if chosen_presentation is None or candidate.presentation_id == chosen_presentation.pk:
            chosen_session = candidate
            chosen_presentation = candidate.presentation
            completed = completed.filter(presentation=chosen_presentation)
        else:
            raw_session = ""
    sessions = list(completed.order_by("-created_at")[:100])
    if chosen_session is None and sessions:
        chosen_session = sessions[0]
        if chosen_presentation is None:
            chosen_presentation = chosen_session.presentation
    data = _report(chosen_session) if chosen_session else None
    export_feature = entitlement(tenant, "pdf_excel_export")
    return render(request, "live_sessions/analytics.html", {
        "tenant": tenant, "presentations": presentations, "sessions": sessions,
        "chosen_presentation": chosen_presentation, "chosen_session": chosen_session,
        "selected_session_id": raw_session,
        "report": data, "report_too_large": chosen_session is not None and data is None,
        "can_export": export_feature["enabled"] and export_feature["implemented"],
        "nav_active": "sessions", "breadcrumb_section": "Sessões ao vivo",
        "breadcrumb_section_url": "live_list", "breadcrumb": "MiVote Analytics",
    })


def _export(request, session_id, renderer, mime, suffix):
    live = _completed(presenter_session(request, session_id))
    _allowed(live.tenant, "advanced_reports")
    _allowed(live.tenant, "pdf_excel_export")
    cutoff = _history_cutoff(live.tenant)
    if cutoff is not None and live.created_at < cutoff:
        raise Http404
    allowed = _download_allowed(request, live)
    if allowed is None:
        return HttpResponse("Limite de exportação indisponível.", status=503,
                            content_type="text/plain; charset=utf-8")
    if not allowed:
        return HttpResponse("Limite de exportações por minuto atingido.", status=429,
                            content_type="text/plain; charset=utf-8")
    data = _report(live)
    if data is None:
        return HttpResponse("Relatório acima do limite de exportação.", status=413, content_type="text/plain; charset=utf-8")
    try:
        content = renderer(data)
    except AnalyticsTooLarge:
        return HttpResponse("Arquivo acima do limite de exportação.", status=413, content_type="text/plain; charset=utf-8")
    response = HttpResponse(content, content_type=mime)
    response["Content-Disposition"] = f'attachment; filename="mivote-analytics-{live.pk}.{suffix}"'
    response["Cache-Control"] = "no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
@require_GET
def export_pdf(request, session_id):
    return _export(request, session_id, render_pdf, "application/pdf", "pdf")


@login_required
@require_GET
def export_xlsx(request, session_id):
    return _export(request, session_id, render_xlsx,
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx")
