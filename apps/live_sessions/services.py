"""Transições e votos: o PostgreSQL permanece fonte de verdade."""

import hashlib
import secrets

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.utils import timezone

from apps.presentations.models import Presentation

from .models import LiveSession, Participant, Response, SessionChoice, SessionQuestion


ACTIVE_STATES = [LiveSession.State.LOBBY, LiveSession.State.OPEN, LiveSession.State.CLOSED, LiveSession.State.RESULTS]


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
        live.current_question = first
        live.state = LiveSession.State.OPEN
        live.started_at = timezone.now()
        live.show_results = False
    elif action == "close" and state == LiveSession.State.OPEN:
        live.state = LiveSession.State.CLOSED
    elif action == "results" and state == LiveSession.State.CLOSED:
        live.state = LiveSession.State.RESULTS
        live.show_results = True
    elif action == "next" and state in (LiveSession.State.CLOSED, LiveSession.State.RESULTS):
        next_question = live.questions.filter(order__gt=live.current_question.order).order_by("order").first()
        if next_question is None:
            raise ValidationError("Esta é a última pergunta. Finalize a sessão.")
        live.current_question = next_question
        live.state = LiveSession.State.OPEN
        live.show_results = False
    elif action == "finish" and state in (LiveSession.State.CLOSED, LiveSession.State.RESULTS):
        live.state = LiveSession.State.FINISHED
        live.ended_at = timezone.now()
        live.show_results = False
    elif action == "cancel" and state == LiveSession.State.LOBBY:
        live.state = LiveSession.State.CANCELLED
        live.ended_at = timezone.now()
    else:
        raise ValidationError("Transição de sessão não permitida.")
    live.revision += 1
    live.save()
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
    live.revision += 1
    live.save(update_fields=["revision"])
    return participant, token


@transaction.atomic
def record_response(session_id, participant_id, choice_id):
    live = LiveSession.objects.select_for_update().get(pk=session_id)
    if live.state != LiveSession.State.OPEN or live.current_question_id is None:
        raise ValidationError("A pergunta não está aberta para respostas.")
    participant = Participant.objects.get(pk=participant_id, session=live, state=Participant.State.JOINED)
    choice = SessionChoice.objects.get(pk=choice_id, question=live.current_question)
    response, created = Response.objects.get_or_create(
        session=live, participant=participant, question=live.current_question,
        defaults={"choice": choice},
    )
    if not created:
        raise ValidationError("Você já respondeu a esta pergunta.")
    live.revision += 1
    live.save(update_fields=["revision"])
    return response


def result_rows(question):
    return list(question.choices.annotate(response_count=Count("responses")).order_by("order"))
