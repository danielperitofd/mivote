"""Transições e votos: o PostgreSQL permanece fonte de verdade."""

import hashlib
import secrets
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.utils import timezone

from apps.presentations.models import Presentation

from .models import EligibleParticipant, LiveSession, Participant, Response, SessionChoice, SessionQuestion
from .events import publish_after_commit, publish_transient_after_commit
from .presence import PresenceUnavailable, participant_ids


ACTIVE_STATES = [LiveSession.State.LOBBY, LiveSession.State.OPEN, LiveSession.State.CLOSED, LiveSession.State.RESULTS]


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
    live.state = LiveSession.State.OPEN
    live.show_results = False
    live.question_deadline = now + timedelta(seconds=live.timeout_seconds) if live.timeout_seconds else None


def _complete_question(live, now):
    """Chamado com lock da sessão após o último voto ou prazo vencido."""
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
def configure_session(session_id, *, mode, timeout_seconds=None, publish_results=False, finish_after_last=True):
    live = LiveSession.objects.select_for_update().get(pk=session_id)
    if live.state != LiveSession.State.LOBBY:
        raise ValidationError("Configurações só podem ser alteradas no lobby.")
    if mode not in LiveSession.AdvanceMode.values:
        raise ValidationError("Modo de avanço inválido.")
    if timeout_seconds is not None and (not isinstance(timeout_seconds, int) or not 5 <= timeout_seconds <= 3600):
        raise ValidationError("Prazo entre 5 e 3600 segundos obrigatório.")
    if mode == LiveSession.AdvanceMode.TIMER and timeout_seconds is None:
        raise ValidationError("O modo legado com prazo exige um limite entre 5 e 3600 segundos.")
    live.advance_mode = mode
    live.timeout_seconds = timeout_seconds
    live.publish_results_automatically = bool(publish_results)
    live.finish_after_last = bool(finish_after_last)
    _notify(live, "session.state_changed")
    return live


def _snapshot(presentation, live):
    questions = list(presentation.questions.prefetch_related("choices").order_by("order"))
    if not questions or any(not q.text.strip() or not 2 <= len(q.choices.all()) <= 6 or any(not c.text.strip() for c in q.choices.all()) for q in questions):
        raise ValidationError("A apresentação precisa de perguntas válidas com duas a seis alternativas.")
    for position, question in enumerate(questions):
        snapshot = SessionQuestion.objects.create(session=live, source_question=question, text=question.text, order=position)
        SessionChoice.objects.bulk_create([
            SessionChoice(question=snapshot, source_choice=choice, text=choice.text, order=index)
            for index, choice in enumerate(question.choices.all())
        ])


def create_session(presentation, presenter):
    # A restrição parcial resolve colisões entre workers; cada tentativa usa
    # um savepoint novo para recuperar uma colisão sem deixar sessão parcial.
    for _ in range(24):
        pin = f"{secrets.randbelow(1_000_000):06d}"
        try:
            with transaction.atomic():
                source = Presentation.objects.select_for_update().get(pk=presentation.pk, tenant=presentation.tenant)
                if source.status != Presentation.Status.READY:
                    raise ValidationError("Marque a apresentação como pronta antes de abrir uma sessão.")
                live = LiveSession.objects.create(tenant=source.tenant, presentation=source, presenter=presenter, pin=pin)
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
    if action == "start" and state == LiveSession.State.LOBBY:
        first = live.questions.order_by("order").first()
        if first is None:
            raise ValidationError("Sessão sem perguntas.")
        now = timezone.now()
        _open_question(live, first, now)
        live.started_at = now
        event = "question.opened"
    elif action == "reopen_empty" and state == LiveSession.State.OPEN:
        if EligibleParticipant.objects.filter(session=live, question=live.current_question).exists() or Response.objects.filter(session=live, question=live.current_question).exists():
            raise ValidationError("Esta pergunta já possui elegíveis ou respostas; não é possível redefinir o conjunto.")
        _open_question(live, live.current_question, timezone.now())
        if not EligibleParticipant.objects.filter(session=live, question=live.current_question).exists():
            raise ValidationError("Nenhum participante presente. Peça que abram a sala e tente novamente.")
        event = "question.opened"
    elif action == "close" and state == LiveSession.State.OPEN:
        live.state = LiveSession.State.RESULTS if live.publish_results_automatically else LiveSession.State.CLOSED
        live.show_results = live.publish_results_automatically
        live.question_deadline = None
        event = "results.published" if live.publish_results_automatically else "question.closed"
    elif action == "results" and state == LiveSession.State.CLOSED:
        live.state = LiveSession.State.RESULTS
        live.show_results = True
        live.question_deadline = None
        event = "results.published"
    elif action == "next" and state in (LiveSession.State.CLOSED, LiveSession.State.RESULTS):
        next_question = live.questions.filter(order__gt=live.current_question.order).order_by("order").first()
        if next_question is None:
            raise ValidationError("Esta é a última pergunta. Finalize a sessão.")
        _open_question(live, next_question, timezone.now())
        event = "question.opened"
    elif action == "finish" and state in (LiveSession.State.CLOSED, LiveSession.State.RESULTS):
        live.state = LiveSession.State.FINISHED
        live.ended_at = timezone.now()
        live.show_results = False
        live.question_deadline = None
        event = "session.finished"
    elif action == "cancel" and state == LiveSession.State.LOBBY:
        live.state = LiveSession.State.CANCELLED
        live.ended_at = timezone.now()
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
    token = secrets.token_urlsafe(32)
    participant = Participant.objects.create(
        session=live, nickname=nickname.strip(), identity_hash=hashlib.sha256(token.encode()).hexdigest(),
    )
    publish_transient_after_commit(live.pk, "participant.joined")
    return participant, token


@transaction.atomic
def record_response(session_id, participant_id, choice_id):
    live = LiveSession.objects.select_for_update().get(pk=session_id)
    if live.state != LiveSession.State.OPEN or live.current_question_id is None:
        raise ValidationError("A pergunta não está aberta para respostas.")
    if live.question_deadline and live.question_deadline <= timezone.now():
        raise ValidationError("O prazo desta pergunta terminou.")
    participant = Participant.objects.get(pk=participant_id, session=live, state=Participant.State.JOINED)
    if not EligibleParticipant.objects.filter(session=live, question=live.current_question, participant=participant).exists():
        raise ValidationError("Você entrou após a abertura desta pergunta. Aguarde a próxima.")
    choice = SessionChoice.objects.get(pk=choice_id, question=live.current_question)
    response, created = Response.objects.get_or_create(
        session=live, participant=participant, question=live.current_question,
        defaults={"choice": choice},
    )
    if not created:
        raise ValidationError("Você já respondeu a esta pergunta.")
    event = "response.count_changed"
    if live.advance_mode != LiveSession.AdvanceMode.MANUAL:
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
    elif live.state == LiveSession.State.RESULTS and live.publish_results_automatically:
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
