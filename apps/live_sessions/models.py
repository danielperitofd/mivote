import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class LiveSession(models.Model):
    class State(models.TextChoices):
        LOBBY = "lobby", "Sala de espera"
        OPEN = "open", "Pergunta aberta"
        CLOSED = "closed", "Respostas encerradas"
        RESULTS = "results", "Resultados"
        CORRECTION = "correction", "Correção"
        PODIUM = "podium", "Pódio"
        FINISHED = "finished", "Finalizada"
        CANCELLED = "cancelled", "Cancelada"

    class AdvanceMode(models.TextChoices):
        MANUAL = "manual", "Manual"
        ALL_ANSWERED = "all_answered", "Todos os elegíveis responderam"
        TIMER = "timer", "Elegíveis ou prazo"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.PROTECT, related_name="live_sessions")
    presentation = models.ForeignKey("presentations.Presentation", on_delete=models.PROTECT, related_name="live_sessions")
    kind = models.CharField(max_length=12, choices=[("opinion", "Enquete de opinião"), ("quiz", "Quiz competitivo")], default="opinion")
    presenter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="live_sessions")
    pin = models.CharField(max_length=6)
    state = models.CharField(max_length=12, choices=State.choices, default=State.LOBBY)
    current_question = models.ForeignKey("SessionQuestion", on_delete=models.SET_NULL, null=True, blank=True, related_name="current_in_sessions")
    advance_mode = models.CharField(max_length=16, choices=AdvanceMode.choices, default=AdvanceMode.MANUAL)
    show_results = models.BooleanField(default=False)
    publish_results_automatically = models.BooleanField(default=False)
    finish_after_last = models.BooleanField(default=True)
    timeout_seconds = models.PositiveSmallIntegerField(null=True, blank=True)
    question_deadline = models.DateTimeField(null=True, blank=True)
    lobby_deadline = models.DateTimeField(null=True, blank=True)
    lobby_waiting_for_participants = models.BooleanField(default=False)
    participant_limit_snapshot = models.PositiveIntegerField(null=True, blank=True)
    lobby_seconds = models.PositiveSmallIntegerField(default=60)
    podium_seconds = models.PositiveSmallIntegerField(default=5)
    paused_at = models.DateTimeField(null=True, blank=True)
    revision = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["tenant", "created_at"], name="live_tenant_created")]
        constraints = [
            models.UniqueConstraint(fields=["pin"], condition=Q(state__in=["lobby", "open", "closed", "results", "correction", "podium"]), name="unique_active_live_pin"),
            models.CheckConstraint(condition=Q(advance_mode__in=["manual", "all_answered", "timer"]), name="valid_live_advance_mode"),
            models.CheckConstraint(condition=Q(timeout_seconds__isnull=True) | Q(timeout_seconds__gte=5, timeout_seconds__lte=3600), name="valid_live_timeout"),
            models.CheckConstraint(condition=Q(lobby_seconds__gte=5, lobby_seconds__lte=3600), name="valid_quiz_lobby_seconds"),
            models.CheckConstraint(condition=Q(podium_seconds__gte=1, podium_seconds__lte=120), name="valid_quiz_podium_seconds"),
        ]


class SessionQuestion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(LiveSession, on_delete=models.CASCADE, related_name="questions")
    source_question = models.ForeignKey("presentations.Question", on_delete=models.SET_NULL, null=True, blank=True)
    text = models.CharField(max_length=240)
    order = models.PositiveIntegerField()
    opened_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["order"]
        constraints = [models.UniqueConstraint(fields=["session", "order"], name="unique_session_question_order")]


class SessionChoice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    question = models.ForeignKey(SessionQuestion, on_delete=models.CASCADE, related_name="choices")
    source_choice = models.ForeignKey("presentations.Choice", on_delete=models.SET_NULL, null=True, blank=True)
    text = models.CharField(max_length=120)
    order = models.PositiveIntegerField()
    is_correct = models.BooleanField(default=False)

    class Meta:
        ordering = ["order"]
        constraints = [models.UniqueConstraint(fields=["question", "order"], name="unique_session_choice_order"), models.UniqueConstraint(fields=["question"], condition=Q(is_correct=True), name="one_correct_session_choice")]


class Participant(models.Model):
    class State(models.TextChoices):
        JOINED = "joined", "Inscrito"
        LEFT = "left", "Saiu"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(LiveSession, on_delete=models.CASCADE, related_name="participants")
    nickname = models.CharField(max_length=80, blank=True)
    identity_hash = models.CharField(max_length=64, unique=True)
    state = models.CharField(max_length=8, choices=State.choices, default=State.JOINED)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["session", "joined_at"], name="participant_session_joined")]


class Response(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(LiveSession, on_delete=models.CASCADE, related_name="responses")
    participant = models.ForeignKey(Participant, on_delete=models.PROTECT, related_name="responses")
    question = models.ForeignKey(SessionQuestion, on_delete=models.PROTECT, related_name="responses")
    choice = models.ForeignKey(SessionChoice, on_delete=models.PROTECT, related_name="responses")
    created_at = models.DateTimeField(auto_now_add=True)
    points = models.PositiveSmallIntegerField(default=0)
    elapsed_ms = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["participant", "question"], name="unique_participant_question_response")]
        indexes = [models.Index(fields=["session", "question"], name="response_session_question")]


class EligibleParticipant(models.Model):
    """Conjunto congelado ao abrir a pergunta; desconexão não o altera."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(LiveSession, on_delete=models.CASCADE, related_name="eligibilities")
    question = models.ForeignKey(SessionQuestion, on_delete=models.CASCADE, related_name="eligibilities")
    participant = models.ForeignKey(Participant, on_delete=models.CASCADE, related_name="eligibilities")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["question", "participant"], name="unique_question_eligible")]
        indexes = [models.Index(fields=["session", "question"], name="eligible_session_question")]
