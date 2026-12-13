from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from apps.billing.entitlements import enforce_quota
from apps.tenants.models import Tenant

from .models import Choice, Presentation, Question


def _next_order(queryset):
    current = queryset.aggregate(value=Max("order"))["value"]
    return 0 if current is None else current + 1


def _locked_tenant(tenant_id):
    # Tenant.plan is nullable: locking a LEFT JOIN is rejected by PostgreSQL.
    return Tenant.objects.select_for_update().get(pk=tenant_id)


@transaction.atomic
def create_presentation(tenant, author, **fields):
    tenant = _locked_tenant(tenant.pk)
    enforce_quota(tenant, "presentation_count", Presentation.objects.filter(tenant=tenant).count())
    row = Presentation(tenant=tenant, author=author, **fields)
    row.full_clean()
    row.save()
    return row


def mark_draft(presentation_id):
    Presentation.objects.filter(pk=presentation_id, status=Presentation.Status.READY).update(
        status=Presentation.Status.DRAFT, updated_at=timezone.now(),
    )


def _reorder(model, parent_field, parent_id, ordered_ids):
    rows = list(model.objects.select_for_update().filter(**{parent_field: parent_id}).order_by("order"))
    if len(rows) != len(ordered_ids) or {str(row.pk) for row in rows} != set(ordered_ids):
        raise ValidationError("A ordem enviada não corresponde aos itens desta apresentação.")
    offset = (max((row.order for row in rows), default=-1) + len(rows) + 1)
    # Two passes avoid transient UNIQUE collisions on SQLite and PostgreSQL.
    for index, row in enumerate(rows):
        model.objects.filter(pk=row.pk).update(order=offset + index)
    for index, item_id in enumerate(ordered_ids):
        model.objects.filter(pk=item_id, **{parent_field: parent_id}).update(order=index)


@transaction.atomic
def create_question(presentation, text="Nova pergunta"):
    tenant = _locked_tenant(presentation.tenant_id)
    presentation = Presentation.objects.select_for_update().get(pk=presentation.pk, tenant=tenant)
    enforce_quota(tenant, "questions_per_presentation", Question.objects.filter(presentation=presentation).count())
    order = _next_order(Question.objects.filter(presentation=presentation))
    question = Question(presentation=presentation, text=text, order=order)
    question.full_clean()
    question.save()
    Choice.objects.create(question=question, text="Alternativa A", order=0)
    Choice.objects.create(question=question, text="Alternativa B", order=1)
    mark_draft(presentation.pk)
    return question


@transaction.atomic
def duplicate_presentation(source, author):
    tenant = _locked_tenant(source.tenant_id)
    source = Presentation.objects.select_for_update().get(pk=source.pk, tenant=source.tenant)
    enforce_quota(tenant, "presentation_count", Presentation.objects.filter(tenant=tenant).count())
    enforce_quota(tenant, "questions_per_presentation", 0, increase=source.questions.count())
    clone = Presentation.objects.create(
        tenant=source.tenant, author=author, title=f"{source.title} (cópia)"[:120],
        description=source.description, kind=source.kind, status=Presentation.Status.DRAFT,
    )
    for question in source.questions.prefetch_related("choices").all():
        copy = Question.objects.create(
            presentation=clone, text=question.text, interaction_type=question.interaction_type, order=question.order,
        )
        Choice.objects.bulk_create([
            Choice(question=copy, text=choice.text, order=choice.order, is_correct=choice.is_correct) for choice in question.choices.all()
        ])
    return clone


@transaction.atomic
def duplicate_question(question):
    tenant = _locked_tenant(question.presentation.tenant_id)
    presentation = Presentation.objects.select_for_update().get(pk=question.presentation_id, tenant=tenant)
    enforce_quota(tenant, "questions_per_presentation", Question.objects.filter(presentation=presentation).count())
    question = Question.objects.prefetch_related("choices").get(pk=question.pk, presentation=presentation)
    order = _next_order(Question.objects.filter(presentation=presentation))
    copy = Question.objects.create(
        presentation=presentation, text=f"{question.text} (cópia)"[:240],
        interaction_type=question.interaction_type, order=order,
    )
    Choice.objects.bulk_create([Choice(question=copy, text=c.text, order=c.order, is_correct=c.is_correct) for c in question.choices.all()])
    mark_draft(presentation.pk)
    return copy


@transaction.atomic
def delete_question(question):
    parent = Presentation.objects.select_for_update().get(pk=question.presentation_id)
    question.delete()
    ids = [str(pk) for pk in Question.objects.filter(presentation=parent).order_by("order").values_list("pk", flat=True)]
    _reorder(Question, "presentation_id", parent.pk, ids)
    mark_draft(parent.pk)


@transaction.atomic
def reorder_questions(presentation, ordered_ids):
    Presentation.objects.select_for_update().get(pk=presentation.pk)
    _reorder(Question, "presentation_id", presentation.pk, ordered_ids)
    mark_draft(presentation.pk)


@transaction.atomic
def add_choice(question, text):
    Question.objects.select_for_update().get(pk=question.pk)
    count = Choice.objects.filter(question=question).count()
    if count >= 6:
        raise ValidationError("Cada pergunta aceita até seis alternativas.")
    order = _next_order(Choice.objects.filter(question=question))
    choice = Choice(question=question, text=text, order=order)
    choice.full_clean()
    choice.save()
    mark_draft(question.presentation_id)
    return choice


@transaction.atomic
def delete_choice(choice):
    Question.objects.select_for_update().get(pk=choice.question_id)
    if Choice.objects.filter(question_id=choice.question_id).count() <= 2:
        raise ValidationError("Cada pergunta precisa de pelo menos duas alternativas.")
    question_id = choice.question_id
    choice.delete()
    ids = [str(pk) for pk in Choice.objects.filter(question_id=question_id).order_by("order").values_list("pk", flat=True)]
    _reorder(Choice, "question_id", question_id, ids)
    mark_draft(Question.objects.get(pk=question_id).presentation_id)


@transaction.atomic
def reorder_choices(question, ordered_ids):
    Question.objects.select_for_update().get(pk=question.pk)
    _reorder(Choice, "question_id", question.pk, ordered_ids)
    mark_draft(question.presentation_id)


@transaction.atomic
def save_imported_presentation(draft, tenant, user, existing=None, receipt_nonce=None):
    """Persist an already validated import in one transaction; append on existing rows."""
    from django.db.models import Max
    from .models import Choice, Presentation, Question

    tenant = _locked_tenant(tenant.pk)

    if existing is None:
        enforce_quota(tenant, "presentation_count", Presentation.objects.filter(tenant=tenant).count())
        enforce_quota(tenant, "questions_per_presentation", 0, increase=len(draft.questions))
        row = Presentation(tenant=tenant, author=user, title=draft.title,
                           description=draft.description,
                           kind=Presentation.Kind.QUIZ if draft.mode == "QUIZ" else Presentation.Kind.OPINION)
        row.full_clean()
        row.save()
        start = 0
    else:
        row = Presentation.objects.select_for_update().get(pk=existing.pk, tenant=tenant)
        enforce_quota(tenant, "questions_per_presentation", row.questions.count(), increase=len(draft.questions))
        if row.kind != (Presentation.Kind.QUIZ if draft.mode == "QUIZ" else Presentation.Kind.OPINION):
            raise ValidationError("A modalidade importada difere da apresentação existente.")
        row.title = draft.title
        row.description = draft.description
        row.status = Presentation.Status.DRAFT
        row.full_clean()
        row.save(update_fields=["title", "description", "status", "updated_at"])
        last_order = row.questions.aggregate(last=Max("order"))["last"]
        start = 0 if last_order is None else last_order + 1
    for offset, imported in enumerate(draft.questions):
        question = Question(presentation=row, text=imported.text, order=start + offset)
        question.full_clean()
        question.save()
        for index, choice_text in enumerate(imported.choices, 1):
            choice = Choice(question=question, text=choice_text, order=index - 1,
                            is_correct=imported.correct == index)
            choice.full_clean()
            choice.save()
    if receipt_nonce is not None:
        from .models import ImportReceipt
        ImportReceipt.objects.create(nonce=receipt_nonce, tenant=tenant, user=user, presentation=row)
    return row
