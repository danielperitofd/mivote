"""Transições e votos: o PostgreSQL permanece fonte de verdade."""

import hashlib
import secrets
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Sum, Avg, Q
from django.utils import timezone

from apps.presentations.models import Presentation
from apps.tenants.models import Tenant

from .models import EligibleParticipant, LiveSession, Participant, Response, SessionChoice, SessionQuestion
from .events import publish_after_commit, publish_transient_after_commit
from .presence import PresenceUnavailable, participant_ids
from apps.billing.entitlements import entitlement
from django.conf import settings


ACTIVE_STATES = [LiveSession.State.LOBBY, LiveSession.State.OPEN, LiveSession.State.CLOSED, LiveSession.State.RESULTS, LiveSession.State.CORRECTION, LiveSession.State.PODIUM]


def _notify(live, event):
    live.revision += 1
    live.save()
    publish_after_commit(live.pk, live.revision, event)


def presence_changed(session_id):
    # Presença é efêmera. Nunca grava no PostgreSQL nem força reload do cliente.
    publish_transient_after_commit(session_id, "participant.presence_changed")


def _open_question(live, question, now):
    try:
        present = participant_ids(live.pk)
    except PresenceUnavailable as exc:
        raise ValidationError("Presença indisponível. Tente novamente; nenhuma pergunta foi aberta.") from exc
    eligible = list(Participant.objects.filter(session=live, state=Participant.State.JOINED, pk__in=present).values_list("pk", flat=True))
    EligibleParticipant.objects.bulk_create([
        EligibleParticipant(session=live, question=question, participant_id=pk) for pk in eligible
    ])
    live.current_question = question
    question.opened_at = now
    question.save(update_fields=["opened_at"])
    live.state = LiveSession.State.OPEN
    live.show_results = False
    live.question_deadline = now + timedelta(seconds=live.timeout_seconds) if live.timeout_seconds else None


def _complete_question(live, now):
    """Chamado com lock da sessão após o último voto ou prazo vencido."""
    if live.kind == Presentation.Kind.QUIZ:
        live.state = LiveSession.State.CORRECTION
        live.show_results = True
        live.question_deadline = now + timedelta(seconds=1)
        return "question.closed"
    if live.publish_results_automatically:
        live.state = LiveSession.State.RESULTS
        live.show_results = True
        # Exibição breve, avançada pelo processador durável de prazos.
        live.question_deadline = now + timedelta(seconds=5)
        return "results.published"
    following = live.questions.filter(order__gt=live.current_question.order).order_by("order").first()
    if following:
        try:
            _open_question(live, following, now)
            return "question.opened"
        except ValidationError:
            # Voto já confirmado não pode ser desfeito por falha temporária da presença.
            live.state = LiveSession.State.CLOSED
            live.question_deadline = None
            return "question.closed"
    if live.finish_after_last:
        live.state = LiveSession.State.FINISHED
        live.ended_at = now
        live.question_deadline = None
        return "session.finished"
    live.state = LiveSession.State.CLOSED
    live.question_deadline = None
    return "question.closed"


@transaction.atomic
def configure_session(session_id, *, mode, timeout_seconds=None, publish_results=False, finish_after_last=True, lobby_seconds=60, podium_seconds=5):
    live = LiveSession.objects.select_for_update().get(pk=session_id)
    if live.state != LiveSession.State.LOBBY or live.lobby_deadline is not None:
        raise ValidationError("Configurações só podem ser alteradas no lobby.")
    if mode not in LiveSession.AdvanceMode.values:
        raise ValidationError("Modo de avanço inválido.")
    if timeout_seconds is not None and (not isinstance(timeout_seconds, int) or not 5 <= timeout_seconds <= 3600):
        raise ValidationError("Prazo entre 5 e 3600 segundos obrigatório.")
    if mode == LiveSession.AdvanceMode.TIMER and timeout_seconds is None:
        raise ValidationError("O modo legado com prazo exige um limite entre 5 e 3600 segundos.")
    if not isinstance(lobby_seconds, int) or not 5 <= lobby_seconds <= 3600 or not isinstance(podium_seconds, int) or not 1 <= podium_seconds <= 120:
        raise ValidationError("Lobby: 5–3600 s; pódio: 1–120 s.")
    if live.kind == Presentation.Kind.QUIZ and (mode == LiveSession.AdvanceMode.MANUAL or timeout_seconds is None):
        raise ValidationError("Quiz automático exige SmartFlow e prazo por pergunta.")
    if live.kind == Presentation.Kind.QUIZ and (not publish_results or not finish_after_last):
        raise ValidationError("O Quiz exige correção, pódio e ranking final automáticos.")
    live.advance_mode = mode
    live.timeout_seconds = timeout_seconds
    live.publish_results_automatically = bool(publish_results)
    live.finish_after_last = bool(finish_after_last)
    live.lobby_seconds = lobby_seconds
    live.podium_seconds = podium_seconds
    _notify(live, "session.state_changed")
    return live


def _snapshot(presentation, live):
    questions = list(presentation.questions.prefetch_related("choices").order_by("order"))
    if not questions or any(not q.text.strip() or not 2 <= len(q.choices.all()) <= 6 or any(not c.text.strip() for c in q.choices.all()) or (presentation.kind == Presentation.Kind.QUIZ and sum(c.is_correct for c in q.choices.all()) != 1) for q in questions):
        raise ValidationError("A apresentação precisa de perguntas válidas com duas a seis alternativas.")
    for position, question in enumerate(questions):
        snapshot = SessionQuestion.objects.create(session=live, source_question=question, text=question.text, order=position)
        SessionChoice.objects.bulk_create([
            SessionChoice(question=snapshot, source_choice=choice, text=choice.text, order=index, is_correct=choice.is_correct if presentation.kind == Presentation.Kind.QUIZ else False)
            for index, choice in enumerate(question.choices.all())
        ])


def create_session(presentation, presenter):
    # A restrição parcial resolve colisões entre workers; cada tentativa usa
    # um savepoint novo para recuperar uma colisão sem deixar sessão parcial.
    for _ in range(24):
        pin = f"{secrets.randbelow(1_000_000):06d}"
        try:
            with transaction.atomic():
                # Use the same Tenant -> Presentation lock order as quota writes.
                tenant = Tenant.objects.select_for_update().get(pk=presentation.tenant_id)
                source = Presentation.objects.select_for_update().get(pk=presentation.pk, tenant=tenant)
                if source.status != Presentation.Status.READY:
                    raise ValidationError("Marque a apresentação como pronta antes de abrir uma sessão.")
                quiz = source.kind == Presentation.Kind.QUIZ
                capacity = entitlement(tenant, "participants_per_session")
                if tenant.plan and tenant.plan.code == "enterprise" and not capacity["enabled"]:
                    raise ValidationError("Configure a capacidade negociada deste workspace antes de abrir a sessão.")
                live = LiveSession.objects.create(tenant=tenant, presentation=source, presenter=presenter, pin=pin, kind=source.kind, advance_mode=LiveSession.AdvanceMode.TIMER if quiz else LiveSession.AdvanceMode.MANUAL, timeout_seconds=20 if quiz else None, publish_results_automatically=quiz, participant_limit_snapshot=capacity["limit"] if capacity["enabled"] else None)
                _snapshot(source, live)
                return live
        except IntegrityError as exc:
            # Somente colisão de PIN permite uma nova tentativa.
            if LiveSession.objects.filter(pin=pin, state__in=ACTIVE_STATES).exists():
                continue
            raise exc
    raise ValidationError("Não foi possível reservar um PIN exclusivo. Tente novamente.")


@transaction.atomic
def transition(session_id, action):
    live = LiveSession.objects.select_for_update().get(pk=session_id)
    state = live.state
    if action == "start" and state == LiveSession.State.LOBBY and live.paused_at is None:
        first = live.questions.order_by("order").first()
        if first is None:
            raise ValidationError("Sessão sem perguntas.")
        now = timezone.now()
        _open_question(live, first, now)
        live.started_at = now
        live.lobby_deadline = None
        live.lobby_waiting_for_participants = False
        event = "question.opened"
    elif action == "release" and state == LiveSession.State.LOBBY and live.kind == Presentation.Kind.QUIZ and live.lobby_deadline is None and live.paused_at is None:
        live.lobby_deadline = timezone.now() + timedelta(seconds=live.lobby_seconds)
        live.lobby_waiting_for_participants = False
        event = "session.state_changed"
    elif action == "pause" and state in (LiveSession.State.LOBBY, LiveSession.State.OPEN, LiveSession.State.CORRECTION, LiveSession.State.PODIUM) and live.paused_at is None:
        live.paused_at = timezone.now()
        event = "session.state_changed"
    elif action == "resume" and live.paused_at is not None:
        delta = timezone.now() - live.paused_at
        if live.question_deadline:
            live.question_deadline += delta
        if live.lobby_deadline:
            live.lobby_deadline += delta
        live.paused_at = None
        event = "session.state_changed"
    elif action == "reopen_empty" and state == LiveSession.State.OPEN:
        if EligibleParticipant.objects.filter(session=live, question=live.current_question).exists() or Response.objects.filter(session=live, question=live.current_question).exists():
            raise ValidationError("Esta pergunta já possui elegíveis ou respostas; não é possível redefinir o conjunto.")
        _open_question(live, live.current_question, timezone.now())
        if not EligibleParticipant.objects.filter(session=live, question=live.current_question).exists():
            raise ValidationError("Nenhum participante presente. Peça que abram a sala e tente novamente.")
        event = "question.opened"
    elif action == "close" and state == LiveSession.State.OPEN:
        if live.kind == Presentation.Kind.QUIZ:
            event = _complete_question(live, timezone.now())
        else:
            live.state = LiveSession.State.RESULTS if live.publish_results_automatically else LiveSession.State.CLOSED
            live.show_results = live.publish_results_automatically
            live.question_deadline = None
            event = "results.published" if live.publish_results_automatically else "question.closed"
    elif action == "results" and state == LiveSession.State.CLOSED:
        live.state = LiveSession.State.RESULTS
        live.show_results = True
        live.question_deadline = None
        event = "results.published"
    elif action == "next" and state in (LiveSession.State.CLOSED, LiveSession.State.RESULTS, LiveSession.State.PODIUM, LiveSession.State.CORRECTION):
        next_question = live.questions.filter(order__gt=live.current_question.order).order_by("order").first()
        if next_question is None:
            raise ValidationError("Esta é a última pergunta. Finalize a sessão.")
        _open_question(live, next_question, timezone.now())
        event = "question.opened"
    elif action == "finish" and state in (LiveSession.State.CLOSED, LiveSession.State.RESULTS, LiveSession.State.PODIUM, LiveSession.State.CORRECTION, LiveSession.State.OPEN):
        live.state = LiveSession.State.FINISHED
        live.ended_at = timezone.now()
        live.show_results = False
        live.question_deadline = None
        live.paused_at = None
        event = "session.finished"
    elif action == "cancel" and state == LiveSession.State.LOBBY:
        live.state = LiveSession.State.CANCELLED
        live.ended_at = timezone.now()
        live.lobby_deadline = None
        live.paused_at = None
        event = "session.state_changed"
    else:
        raise ValidationError("Transição de sessão não permitida.")
    _notify(live, event)
    return live


@transaction.atomic
def join_session(session_id, nickname=""):
    live = LiveSession.objects.select_for_update().get(pk=session_id)
    if live.state not in ACTIVE_STATES:
        raise ValidationError("Esta sessão não aceita novos participantes.")
    if len(nickname) > 80:
        raise ValidationError("Apelido longo demais.")
    registered = Participant.objects.filter(session=live).count()
    if registered >= getattr(settings, "MIVOTE_OPERATIONAL_PARTICIPANT_CAP", 500):
        raise ValidationError("Esta sessão atingiu a capacidade operacional. Peça orientação ao apresentador.")
    if live.participant_limit_snapshot is not None and registered >= live.participant_limit_snapshot:
        raise ValidationError("Esta sessão está lotada. Peça orientação ao apresentador.")
    token = secrets.token_urlsafe(32)
    participant = Participant.objects.create(
        session=live, nickname=nickname.strip(), identity_hash=hashlib.sha256(token.encode()).hexdigest(),
    )
    publish_transient_after_commit(live.pk, "participant.joined")
    return participant, token


@transaction.atomic
def record_response(session_id, participant_id, choice_id):
    live = LiveSession.objects.select_for_update().get(pk=session_id)
    if live.paused_at:
        raise ValidationError("O Quiz está pausado. Aguarde a retomada.")
    if live.state != LiveSession.State.OPEN or live.current_question_id is None:
        raise ValidationError("A pergunta não está aberta para respostas.")
    now = timezone.now()
    if live.question_deadline and live.question_deadline <= now:
        raise ValidationError("O prazo desta pergunta terminou.")
    participant = Participant.objects.get(pk=participant_id, session=live, state=Participant.State.JOINED)
    if not EligibleParticipant.objects.filter(session=live, question=live.current_question, participant=participant).exists():
        raise ValidationError("Você entrou após a abertura desta pergunta. Aguarde a próxima.")
    choice = SessionChoice.objects.get(pk=choice_id, question=live.current_question)
    elapsed_ms = max(0, int((now - live.current_question.opened_at).total_seconds() * 1000)) if live.current_question.opened_at else None
    response, created = Response.objects.get_or_create(
        session=live, participant=participant, question=live.current_question,
        defaults={"choice": choice, "points": 1000 if live.kind == Presentation.Kind.QUIZ and choice.is_correct else 0, "elapsed_ms": elapsed_ms},
    )
    if not created:
        raise ValidationError("Você já respondeu a esta pergunta.")
    event = "response.count_changed"
    # No Quiz, todos podem votar cedo, mas a pergunta permanece aberta até
    # o prazo persistido (ou intervenção manual). Enquetes mantêm SmartFlow.
    if live.kind != Presentation.Kind.QUIZ and live.advance_mode != LiveSession.AdvanceMode.MANUAL:
        eligible_count = EligibleParticipant.objects.filter(session=live, question=live.current_question).count()
        answered = Response.objects.filter(session=live, question=live.current_question).count()
        if eligible_count and answered >= eligible_count:
            event = _complete_question(live, timezone.now())
    if event == "response.count_changed":
        publish_transient_after_commit(live.pk, event, audiences=("presenter", "stage"))
    else:
        _notify(live, event)
    return response


@transaction.atomic
def process_deadline(session_id, *, now=None):
    now = now or timezone.now()
    live = LiveSession.objects.select_for_update().get(pk=session_id)
    if live.paused_at:
        return False
    if live.state == LiveSession.State.LOBBY and live.lobby_deadline and live.lobby_deadline <= now:
        present = participant_ids(live.pk)
        if not Participant.objects.filter(session=live, state=Participant.State.JOINED, pk__in=present).exists():
            live.lobby_deadline = None
            live.lobby_waiting_for_participants = True
            _notify(live, "session.state_changed")
            return True
        first = live.questions.order_by("order").first()
        if first is None:
            raise ValidationError("Sessão sem perguntas.")
        _open_question(live, first, now)
        live.started_at = now
        live.lobby_deadline = None
        live.lobby_waiting_for_participants = False
        _notify(live, "question.opened")
        return True
    if live.question_deadline is None or live.question_deadline > now:
        return False
    if live.state == LiveSession.State.OPEN and live.timeout_seconds is not None:
        if not EligibleParticipant.objects.filter(session=live, question=live.current_question).exists():
            live.question_deadline = None
            _notify(live, "session.state_changed")
            return True
        if live.advance_mode == LiveSession.AdvanceMode.MANUAL:
            live.state = LiveSession.State.CLOSED
            live.question_deadline = None
            event = "question.closed"
        else:
            event = _complete_question(live, now)
    elif live.state == LiveSession.State.CORRECTION:
        live.state = LiveSession.State.PODIUM
        live.question_deadline = now + timedelta(seconds=live.podium_seconds)
        event = "results.published"
    elif live.state in (LiveSession.State.RESULTS, LiveSession.State.PODIUM) and live.publish_results_automatically:
        following = live.questions.filter(order__gt=live.current_question.order).order_by("order").first()
        if following:
            _open_question(live, following, now)
            event = "question.opened"
        elif live.finish_after_last:
            live.state = LiveSession.State.FINISHED
            live.ended_at = now
            live.question_deadline = None
            event = "session.finished"
        else:
            live.state = LiveSession.State.CLOSED
            live.question_deadline = None
            event = "question.closed"
    else:
        return False
    _notify(live, event)
    return True


def result_rows(question):
    return list(question.choices.annotate(response_count=Count("responses")).order_by("order"))


def ranking(live, limit=5):
    rows = list(Participant.objects.filter(session=live).annotate(
        points_total=Sum("responses__points"), correct_total=Count("responses", filter=Q(responses__points=1000)),
        answered_total=Count("responses"), avg_correct_ms=Avg("responses__elapsed_ms", filter=Q(responses__points=1000)),
    ))
    rows.sort(key=lambda p: (-(p.points_total or 0), p.avg_correct_ms if p.avg_correct_ms is not None else float("inf"), p.joined_at, str(p.pk)))
    question_count = max(1, live.questions.count())
    for index, participant in enumerate(rows):
        key = (participant.points_total or 0, participant.avg_correct_ms)
        previous = (rows[index - 1].points_total or 0, rows[index - 1].avg_correct_ms) if index else None
        participant.rank = rows[index - 1].rank if index and key == previous else index + 1
        participant.accuracy = round((participant.correct_total or 0) / question_count * 100)
    return rows[:limit]


def podium(live):
    votes = list(Response.objects.filter(session=live, question=live.current_question, points=1000).select_related("participant").order_by("elapsed_ms", "created_at", "pk")[:3])
    for index, vote in enumerate(votes):
        vote.rank = votes[index - 1].rank if index and vote.elapsed_ms == votes[index - 1].elapsed_ms else index + 1
    return votes
