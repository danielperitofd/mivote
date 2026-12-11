import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class Presentation(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Rascunho"
        READY = "ready", "Pronta"

    class Kind(models.TextChoices):
        OPINION = "opinion", "Enquete de opinião"
        QUIZ = "quiz", "Quiz competitivo"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.PROTECT, related_name="presentations")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="authored_presentations")
    title = models.CharField(max_length=120)
    description = models.TextField(max_length=1000, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.OPINION)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["tenant", "updated_at"], name="presentation_tenant_updated")]
        ordering = ["-updated_at"]

    def clean(self):
        if not self.title or not self.title.strip():
            raise ValidationError({"title": "Informe um título."})

    def __str__(self):
        return self.title


class Question(models.Model):
    class Type(models.TextChoices):
        SINGLE_CHOICE = "single_choice", "Escolha única"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    presentation = models.ForeignKey(Presentation, on_delete=models.CASCADE, related_name="questions")
    text = models.CharField(max_length=240)
    interaction_type = models.CharField(max_length=20, choices=Type.choices, default=Type.SINGLE_CHOICE)
    order = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "created_at"]
        constraints = [
            models.UniqueConstraint(fields=["presentation", "order"], name="unique_question_order"),
            models.CheckConstraint(condition=Q(interaction_type="single_choice"), name="valid_question_type"),
        ]

    def clean(self):
        if not self.text or not self.text.strip():
            raise ValidationError({"text": "Informe o enunciado."})


class Choice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="choices")
    text = models.CharField(max_length=120)
    order = models.PositiveIntegerField()
    is_correct = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "created_at"]
        constraints = [
            models.UniqueConstraint(fields=["question", "order"], name="unique_choice_order"),
            models.UniqueConstraint(fields=["question"], condition=Q(is_correct=True), name="one_correct_choice_per_question"),
        ]

    def clean(self):
        if not self.text or not self.text.strip():
            raise ValidationError({"text": "Informe o texto da alternativa."})


class ImportReceipt(models.Model):
    """One durable completion record per signed preview, preventing double submit."""
    nonce = models.UUIDField(primary_key=True)
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    presentation = models.ForeignKey(Presentation, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
