import hashlib

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db.models import Count
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from apps.presentations.access import active_tenant, presentation_for_request

from .access import browser_participant, presenter_session
from .links import participation_link, qr_svg_data_uri
from .models import LiveSession, Participant, Response, SessionChoice
from .services import ACTIVE_STATES, create_session, join_session, record_response, result_rows, transition
from .services import configure_session, presence_changed
from .presence import HTTP_TTL, PresenceUnavailable, online_count, touch


def _error(request, exc):
    messages.error(request, " ".join(exc.messages) if hasattr(exc, "messages") else str(exc))


def _share(live):
    try:
        link = participation_link(live)
        return link, qr_svg_data_uri(link), None
    except ImproperlyConfigured as exc:
        return "", "", str(exc)


def _stats(live):
    current = live.current_question
    count = Participant.objects.filter(session=live).count()
    answered = Response.objects.filter(session=live, question=current).count() if current else 0
    rows = result_rows(current) if current else []
    return count, answered, rows


def _pin_attempt_allowed(request):
    """Limites por navegador e peer; nenhum header de proxy é aceito como IP."""
    get_token(request)
    browser = request.META.get("CSRF_COOKIE", "unknown")
    peer = request.META.get("REMOTE_ADDR", "unknown")
    for label, value, limit in (("browser", browser, 8), ("peer", peer, 240)):
        key = "join_attempts:" + label + ":" + hashlib.sha256(str(value).encode()).hexdigest()
        if cache.add(key, 1, 60):
            continue
        try:
            if cache.incr(key) > limit:
                return False
        except ValueError:
            cache.set(key, 1, 60)
    return True


@login_required
@require_GET
def session_list(request):
    tenant = active_tenant(request)
    rows = LiveSession.objects.filter(tenant=tenant).select_related("presentation").annotate(participant_count=Count("participants", distinct=True), response_count=Count("responses", distinct=True)).order_by("-created_at")
    return render(request, "live_sessions/list.html", {"tenant": tenant, "sessions": rows, "nav_active": "sessions", "breadcrumb": "Sessões ao vivo"})


@login_required
@require_POST
def session_create(request, presentation_id):
    presentation = presentation_for_request(request, presentation_id, write=True)
    try:
        live = create_session(presentation, request.user)
    except ValidationError as exc:
        _error(request, exc)
        return redirect("presentation_editor", presentation_id=presentation_id)
    messages.success(request, "Sala de espera aberta. Compartilhe o PIN para receber participantes.")
    return redirect("live_control", session_id=live.pk)


@login_required
@require_GET
def control(request, session_id):
    live = presenter_session(request, session_id)
    count, answered, rows = _stats(live)
    cumulative_responses = Response.objects.filter(session=live).count()
    eligible = live.eligibilities.filter(question=live.current_question).count() if live.current_question_id else 0
    try:
        connected = online_count(live.pk)
    except PresenceUnavailable:
        connected = None
    share_active = live.state in ACTIVE_STATES
    link, qr, share_error = _share(live) if share_active else ("", "", None)
    return render(request, "live_sessions/control.html", {
        "tenant": live.tenant, "live": live, "participants": count, "answered": answered,
        "participation_percent": round(answered / eligible * 100) if eligible else 0,
        "cumulative_responses": cumulative_responses, "share_active": share_active,
        "connected": connected, "eligible": eligible,
        "results": rows, "total_questions": live.questions.count(), "link": link, "qr": qr,
        "share_error": share_error, "nav_active": "sessions", "breadcrumb_section": "Sessões ao vivo",
        "breadcrumb_section_url": "live_list", "breadcrumb": live.presentation.title,
    })


@login_required
@require_POST
def control_action(request, session_id, action):
    live = presenter_session(request, session_id)
    try:
        transition(live.pk, action)
        messages.success(request, "Estado da sessão atualizado.")
    except ValidationError as exc:
        _error(request, exc)
    return redirect("live_control", session_id=session_id)


@login_required
@require_POST
def control_configure(request, session_id):
    live = presenter_session(request, session_id)
    raw_timeout = request.POST.get("timeout_seconds", "").strip()
    try:
        timeout = int(raw_timeout) if raw_timeout else None
        configure_session(
            live.pk, mode=request.POST.get("advance_mode", ""), timeout_seconds=timeout,
            publish_results=request.POST.get("publish_results") == "automatic",
            finish_after_last=request.POST.get("finish_after_last") == "automatic",
        )
        messages.success(request, "Configuração da sessão salva.")
    except (ValidationError, ValueError) as exc:
        _error(request, exc if isinstance(exc, ValidationError) else ValidationError("Prazo inválido."))
    return redirect("live_control", session_id=live.pk)


@login_required
@require_GET
def stage(request, session_id):
    live = presenter_session(request, session_id)
    _, answered, rows = _stats(live)
    link, qr, share_error = _share(live) if live.state in ACTIVE_STATES else ("", "", None)
    return render(request, "live_sessions/stage.html", {
        "live": live, "answered": answered, "results": rows,
        "total_questions": live.questions.count(), "link": link, "qr": qr, "share_error": share_error,
    })


@login_required
@require_GET
def presenter_status(request, session_id):
    live = presenter_session(request, session_id)
    participants = Participant.objects.filter(session=live).count()
    answered = Response.objects.filter(session=live, question=live.current_question).count() if live.current_question_id else 0
    eligible = live.eligibilities.filter(question=live.current_question).count() if live.current_question_id else 0
    try:
        connected = online_count(live.pk)
    except PresenceUnavailable:
        connected = None
    return JsonResponse({
        "revision": live.revision, "state": live.state,
        "participants": participants, "connected": connected, "eligible": eligible,
        "answered": answered, "participation_percent": round(answered / eligible * 100) if eligible else 0,
        "response_total": Response.objects.filter(session=live).count(),
    })


@require_http_methods(["GET", "POST"])
def join_by_pin(request, pin=None):
    if not _pin_attempt_allowed(request):
        return render(request, "live_sessions/unavailable.html", {"rate_limited": True}, status=429)
    if request.method == "POST":
        pin = request.POST.get("pin", "").strip()
        if len(pin) != 6 or not pin.isdigit():
            messages.error(request, "Informe um PIN numérico de seis dígitos.")
            return redirect("join")
    if not pin or len(pin) != 6 or not pin.isdigit():
        raise Http404
    live = LiveSession.objects.filter(pin=pin, state__in=ACTIVE_STATES).first()
    if live is None:
        return render(request, "live_sessions/unavailable.html", status=404)
    try:
        browser_participant(request, live)
        return redirect("live_room", pin=pin)
    except Http404:
        pass
    if request.method == "POST":
        nickname = request.POST.get("nickname", "").strip()
        try:
            participant, token = join_session(live.pk, nickname)
        except ValidationError as exc:
            _error(request, exc)
        else:
            request.session[f"live_participant_{live.pk}"] = {"id": str(participant.pk), "token": token}
            try:
                touch(live.pk, participant.pk, "http", ttl=HTTP_TTL)
                presence_changed(live.pk)
            except PresenceUnavailable:
                messages.warning(request, "Presença temporariamente indisponível. Recarregue a sala antes da próxima pergunta.")
            return redirect("live_room", pin=pin)
    return render(request, "live_sessions/join.html", {"live": live})


@require_GET
def join_entry(request):
    return render(request, "live_sessions/join.html", {"live": None})


@require_GET
def room(request, pin):
    live = LiveSession.objects.select_related("current_question").filter(pin=pin).order_by("-created_at").first()
    if live is None:
        raise Http404
    participant = browser_participant(request, live)
    try:
        touch(live.pk, participant.pk, "http", ttl=HTTP_TTL)
    except PresenceUnavailable:
        pass
    current = live.current_question
    own_response = Response.objects.filter(participant=participant, question=current).first() if current else None
    eligible = live.eligibilities.filter(question=current, participant=participant).exists() if current else False
    rows = result_rows(current) if current and live.state == LiveSession.State.RESULTS and live.show_results else []
    return render(request, "live_sessions/room.html", {
        "live": live, "participant": participant, "own_response": own_response, "results": rows,
        "choices": list(current.choices.all()) if current else [],
        "eligible": eligible,
    })


@require_POST
def vote(request, pin):
    live = LiveSession.objects.filter(pin=pin, state__in=ACTIVE_STATES).first()
    if live is None:
        raise Http404
    participant = browser_participant(request, live)
    try:
        record_response(live.pk, participant.pk, request.POST.get("choice"))
        messages.success(request, "Resposta registrada.")
    except (ValidationError, SessionChoice.DoesNotExist, ValueError, TypeError) as exc:
        _error(request, exc if isinstance(exc, ValidationError) else ValidationError("Alternativa inválida."))
    return redirect("live_room", pin=pin)


@require_GET
def participant_status(request, pin):
    live = LiveSession.objects.filter(pin=pin).order_by("-created_at").first()
    if live is None:
        raise Http404
    participant = browser_participant(request, live)
    try:
        touch(live.pk, participant.pk, "http", ttl=HTTP_TTL)
    except PresenceUnavailable:
        pass
    return JsonResponse({"revision": live.revision, "state": live.state})
