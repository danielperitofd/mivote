from django.contrib import messages
from apps.core.observability import increment
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError, PermissionDenied
from django.core.signing import BadSignature, SignatureExpired
from django.db import transaction, IntegrityError
from django.core import signing
from django.utils.crypto import constant_time_compare
import hashlib
import uuid
from django.db.models import Count
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .access import active_tenant, choice_for_request, presentation_for_request, question_for_request, WRITE_ROLES
from .forms import ChoiceForm, PresentationForm, QuestionForm, PresentationImportForm
from .models import Choice, Presentation, Question
from .importer import parse_import, revise_import
from .models import ImportReceipt
from apps.billing.entitlements import feature_limit
from .services import (
    add_choice, create_presentation, create_question, delete_choice, delete_question, duplicate_presentation,
    duplicate_question, reorder_choices, reorder_questions,
    mark_draft, save_imported_presentation,
)


def _can_write(request, tenant):
    from apps.tenants.models import Membership
    return Membership.objects.filter(
        tenant=tenant, user=request.user, is_active=True, role__in=WRITE_ROLES,
    ).exists()


def _error(request, exc):
    if hasattr(exc, "messages"):
        messages.error(request, " ".join(exc.messages))
    else:
        messages.error(request, str(exc))


def _editor_url(presentation_id, question_id=None):
    url = reverse("presentation_editor", args=[presentation_id])
    return f"{url}?question={question_id}" if question_id else url


@login_required
@require_GET
def presentation_list(request):
    tenant = active_tenant(request)
    rows = Presentation.objects.filter(tenant=tenant).annotate(question_count=Count("questions"))
    return render(request, "presentations/list.html", {"tenant": tenant, "presentations": rows, "can_edit": _can_write(request, tenant), "can_import": _can_write(request, tenant) and feature_limit(tenant, "bulk_question_import")[0]})


@login_required
@require_http_methods(["GET", "POST"])
def presentation_create(request):
    tenant = active_tenant(request, write=True)
    initial = {"kind": Presentation.Kind.QUIZ if request.GET.get("kind") == "quiz" else Presentation.Kind.OPINION}
    form = PresentationForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            row = create_presentation(tenant, request.user, **form.cleaned_data)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Apresentação criada.")
            return redirect("presentation_editor", presentation_id=row.pk)
    return render(request, "presentations/create.html", {"tenant": tenant, "form": form, "can_import": feature_limit(tenant, "bulk_question_import")[0]})


@login_required
@require_GET
def presentation_editor(request, presentation_id):
    row = presentation_for_request(request, presentation_id)
    questions = list(row.questions.prefetch_related("choices"))
    selected_id = request.GET.get("question")
    selected = next((q for q in questions if str(q.pk) == selected_id), questions[0] if questions else None)
    return render(request, "presentations/editor.html", {
        "tenant": row.tenant, "presentation": row, "questions": questions, "selected": selected,
        "can_edit": _can_write(request, row.tenant), "can_import": _can_write(request, row.tenant) and feature_limit(row.tenant, "bulk_question_import")[0], "presentation_form": PresentationForm(instance=row),
        "question_form": QuestionForm(instance=selected) if selected else None,
        "selected_progress": round((selected.order + 1) / len(questions) * 100) if selected else 0,
        "quiz": row.kind == Presentation.Kind.QUIZ,
        "breadcrumb_section": "Apresentações", "breadcrumb_section_url": "presentation_list",
        "breadcrumb": row.title,
    })


@login_required
@require_POST
def presentation_update(request, presentation_id):
    row = presentation_for_request(request, presentation_id, write=True)
    original_kind = row.kind
    form = PresentationForm(request.POST, instance=row)
    if form.is_valid():
        form.save()
        if row.kind != original_kind:
            mark_draft(row.pk)
        messages.success(request, "Apresentação salva.")
    else:
        messages.error(request, "Revise o título e a descrição da apresentação.")
    return redirect("presentation_editor", presentation_id=row.pk)


@login_required
@require_http_methods(["GET", "POST"])
def presentation_delete(request, presentation_id):
    row = presentation_for_request(request, presentation_id, write=True)
    if request.method == "POST":
        row.delete()
        messages.success(request, "Apresentação excluída.")
        return redirect("presentation_list")
    return render(request, "presentations/confirm_delete.html", {"tenant": row.tenant, "presentation": row})


@login_required
@require_POST
def presentation_duplicate(request, presentation_id):
    row = presentation_for_request(request, presentation_id, write=True)
    try:
        clone = duplicate_presentation(row, request.user)
    except ValidationError as exc:
        _error(request, exc)
        return redirect("presentation_list")
    messages.success(request, "Apresentação duplicada como rascunho.")
    return redirect("presentation_editor", presentation_id=clone.pk)


@login_required
@require_POST
def presentation_ready(request, presentation_id):
    row = presentation_for_request(request, presentation_id, write=True)
    questions = list(row.questions.prefetch_related("choices"))
    if not questions or any(
        not q.text.strip() or not 2 <= q.choices.count() <= 6
        or any(not choice.text.strip() for choice in q.choices.all())
        or (row.kind == Presentation.Kind.QUIZ and sum(choice.is_correct for choice in q.choices.all()) != 1)
        for q in questions
    ):
        messages.error(request, "Inclua perguntas válidas; no Quiz, marque exatamente uma resposta correta por pergunta.")
    else:
        row.status = Presentation.Status.READY
        row.save(update_fields=["status", "updated_at"])
        messages.success(request, "Apresentação marcada como pronta.")
    return redirect("presentation_editor", presentation_id=row.pk)


@login_required
@require_POST
def question_create(request, presentation_id):
    row = presentation_for_request(request, presentation_id, write=True)
    try:
        question = create_question(row)
        messages.success(request, "Pergunta criada com duas alternativas iniciais.")
        return redirect(_editor_url(row.pk, question.pk))
    except ValidationError as exc:
        _error(request, exc)
        return redirect("presentation_editor", presentation_id=row.pk)


@login_required
@require_POST
def question_update(request, presentation_id, question_id):
    question = question_for_request(request, presentation_id, question_id, write=True)
    form = QuestionForm(request.POST, instance=question)
    if form.is_valid():
        form.save()
        mark_draft(question.presentation_id)
        messages.success(request, "Pergunta salva.")
    else:
        messages.error(request, "Informe um enunciado válido de até 240 caracteres.")
    return redirect(_editor_url(presentation_id, question.pk))


@login_required
@require_POST
def question_save_content(request, presentation_id, question_id):
    # A autorização antecede qualquer escrita; cada alternativa pertence à pergunta
    # do tenant ativo e toda a alteração é confirmada numa única transação.
    question = question_for_request(request, presentation_id, question_id, write=True)
    choices = list(question.choices.order_by("order"))
    question_form = QuestionForm(request.POST, instance=question)
    choice_forms = [ChoiceForm({"text": request.POST.get(f"choice_{choice.pk}", "")}, instance=choice)
                    for choice in choices]
    if not question_form.is_valid() or not all(form.is_valid() for form in choice_forms):
        messages.error(request, "Revise o enunciado e todas as alternativas antes de salvar.")
        return redirect(_editor_url(presentation_id, question.pk))
    with transaction.atomic():
        correct_id = request.POST.get("correct_choice", "")
        if question.presentation.kind == Presentation.Kind.QUIZ and correct_id not in {str(choice.pk) for choice in choices}:
            messages.error(request, "Selecione a alternativa correta do Quiz.")
            return redirect(_editor_url(presentation_id, question.pk))
        question_form.save()
        for form in choice_forms:
            form.save()
        if question.presentation.kind == Presentation.Kind.QUIZ:
            Choice.objects.filter(question=question, is_correct=True).update(is_correct=False)
            Choice.objects.filter(question=question, pk=correct_id).update(is_correct=True)
        else:
            Choice.objects.filter(question=question, is_correct=True).update(is_correct=False)
        mark_draft(question.presentation_id)
    messages.success(request, "Pergunta e alternativas salvas.")
    return redirect(_editor_url(presentation_id, question.pk))


@login_required
@require_POST
def question_duplicate(request, presentation_id, question_id):
    question = question_for_request(request, presentation_id, question_id, write=True)
    try:
        clone = duplicate_question(question)
    except ValidationError as exc:
        _error(request, exc)
        return redirect(_editor_url(presentation_id, question_id))
    messages.success(request, "Pergunta duplicada.")
    return redirect(_editor_url(presentation_id, clone.pk))


@login_required
@require_http_methods(["GET", "POST"])
def question_delete(request, presentation_id, question_id):
    question = question_for_request(request, presentation_id, question_id, write=True)
    if request.method == "GET":
        return render(request, "presentations/confirm_item_delete.html", {
            "tenant": question.presentation.tenant, "item_name": question.text,
            "item_kind": "pergunta", "action_url": reverse("question_delete", args=[presentation_id, question_id]),
            "cancel_url": _editor_url(presentation_id, question_id),
        })
    delete_question(question)
    messages.success(request, "Pergunta excluída.")
    return redirect("presentation_editor", presentation_id=presentation_id)


@login_required
@require_POST
def question_reorder(request, presentation_id):
    row = presentation_for_request(request, presentation_id, write=True)
    try:
        reorder_questions(row, request.POST.getlist("ids"))
        messages.success(request, "Perguntas reordenadas.")
    except ValidationError as exc:
        _error(request, exc)
    return redirect("presentation_editor", presentation_id=row.pk)


@login_required
@require_POST
def question_move(request, presentation_id, question_id):
    question = question_for_request(request, presentation_id, question_id, write=True)
    ids = [str(pk) for pk in Question.objects.filter(presentation=question.presentation).order_by("order").values_list("pk", flat=True)]
    index = ids.index(str(question.pk))
    new_index = index + (-1 if request.POST.get("direction") == "up" else 1)
    if 0 <= new_index < len(ids):
        ids[index], ids[new_index] = ids[new_index], ids[index]
        reorder_questions(question.presentation, ids)
        messages.success(request, "Ordem atualizada.")
    return redirect(_editor_url(presentation_id, question.pk))


@login_required
@require_POST
def choice_create(request, presentation_id, question_id):
    question = question_for_request(request, presentation_id, question_id, write=True)
    form = ChoiceForm(request.POST)
    if form.is_valid():
        try:
            add_choice(question, form.cleaned_data["text"])
            messages.success(request, "Alternativa adicionada.")
        except ValidationError as exc:
            _error(request, exc)
    else:
        messages.error(request, "Informe uma alternativa válida de até 120 caracteres.")
    return redirect(_editor_url(presentation_id, question.pk))


@login_required
@require_POST
def choice_update(request, presentation_id, question_id, choice_id):
    choice = choice_for_request(request, presentation_id, question_id, choice_id, write=True)
    form = ChoiceForm(request.POST, instance=choice)
    if form.is_valid():
        form.save()
        mark_draft(choice.question.presentation_id)
        messages.success(request, "Alternativa salva.")
    else:
        messages.error(request, "Informe uma alternativa válida de até 120 caracteres.")
    return redirect(_editor_url(presentation_id, question_id))


@login_required
@require_http_methods(["GET", "POST"])
def choice_delete(request, presentation_id, question_id, choice_id):
    choice = choice_for_request(request, presentation_id, question_id, choice_id, write=True)
    if request.method == "GET":
        return render(request, "presentations/confirm_item_delete.html", {
            "tenant": choice.question.presentation.tenant, "item_name": choice.text,
            "item_kind": "alternativa", "action_url": reverse("choice_delete", args=[presentation_id, question_id, choice_id]),
            "cancel_url": _editor_url(presentation_id, question_id),
        })
    try:
        delete_choice(choice)
        messages.success(request, "Alternativa excluída.")
    except ValidationError as exc:
        _error(request, exc)
    return redirect(_editor_url(presentation_id, question_id))


@login_required
@require_POST
def choice_reorder(request, presentation_id, question_id):
    question = question_for_request(request, presentation_id, question_id, write=True)
    try:
        reorder_choices(question, request.POST.getlist("ids"))
        messages.success(request, "Alternativas reordenadas.")
    except ValidationError as exc:
        _error(request, exc)
    return redirect(_editor_url(presentation_id, question_id))


@login_required
@require_POST
def choice_move(request, presentation_id, question_id, choice_id):
    choice = choice_for_request(request, presentation_id, question_id, choice_id, write=True)
    ids = [str(pk) for pk in Choice.objects.filter(question=choice.question).order_by("order").values_list("pk", flat=True)]
    index = ids.index(str(choice.pk))
    new_index = index + (-1 if request.POST.get("direction") == "up" else 1)
    if 0 <= new_index < len(ids):
        ids[index], ids[new_index] = ids[new_index], ids[index]
        reorder_choices(choice.question, ids)
        messages.success(request, "Ordem das alternativas atualizada.")
    return redirect(_editor_url(presentation_id, question_id))


@login_required
@require_http_methods(["GET", "POST"])
def presentation_import(request, presentation_id=None):
    existing = presentation_for_request(request, presentation_id, write=True) if presentation_id else None
    tenant = existing.tenant if existing else active_tenant(request, write=True)
    enabled, plan_limit = feature_limit(tenant, "bulk_question_import")
    if not enabled:
        raise PermissionDenied("MiVote Express indisponível neste workspace.")
    form = PresentationImportForm(request.POST or None, request.FILES or None)
    preview = None
    token = None
    source = ""
    if request.method == "POST" and form.is_valid():
        source = form.cleaned_data["source"]
        try:
            draft = parse_import(source)
            if existing and existing.kind != (Presentation.Kind.QUIZ if draft.mode == "QUIZ" else Presentation.Kind.OPINION):
                raise ValidationError("A modalidade do arquivo deve corresponder à apresentação existente.")
            current_count = existing.questions.count() if existing else 0
            if plan_limit is not None and current_count + len(draft.questions) > plan_limit:
                raise ValidationError(f"O limite deste workspace é {plan_limit} perguntas por apresentação.")
            identity = {"hash": hashlib.sha256(source.encode("utf-8")).hexdigest(),
                        "user": str(request.user.pk), "tenant": str(tenant.pk),
                        "target": str(existing.pk) if existing else ""}
            if request.POST.get("action") == "confirm":
                try:
                    checked = signing.loads(request.POST.get("preview_token", ""),
                                            salt="mivote-import-v1", max_age=1200)
                except (BadSignature, SignatureExpired) as exc:
                    raise ValidationError("Prévia expirada ou inválida. Revise e confirme novamente.") from exc
                if any(not constant_time_compare(str(checked.get(key, "")), value) for key, value in identity.items()):
                    raise ValidationError("O conteúdo mudou após a prévia. Revise e confirme novamente.")
                try:
                    nonce = uuid.UUID(checked["nonce"])
                except (KeyError, ValueError, TypeError) as exc:
                    raise ValidationError("Prévia inválida. Revise e confirme novamente.") from exc
                completed = ImportReceipt.objects.filter(nonce=nonce, user=request.user, tenant=tenant).first()
                if completed:
                    messages.info(request, "Esta importação já foi concluída.")
                    return redirect("presentation_editor", presentation_id=completed.presentation_id)
                if existing and request.POST.get("confirm_existing") != "yes":
                    raise ValidationError("Confirme que deseja acrescentar perguntas e atualizar título e descrição.")
                preview = revise_import(draft, request.POST)
                try:
                    row = save_imported_presentation(preview, tenant, request.user, existing, receipt_nonce=nonce)
                except IntegrityError:
                    completed = ImportReceipt.objects.filter(nonce=nonce, user=request.user, tenant=tenant).first()
                    if not completed:
                        raise
                    row = completed.presentation
                messages.success(request, f"{len(preview.questions)} perguntas importadas. Revise o rascunho no editor.")
                return redirect("presentation_editor", presentation_id=row.pk)
            preview = draft
            token = signing.dumps({**identity, "nonce": str(uuid.uuid4())}, salt="mivote-import-v1")
        except ValidationError as exc:
            increment("import_rejected")
            form.add_error(None, exc)
            preview = None
    return render(request, "presentations/import.html", {
        "tenant": tenant, "existing": existing, "form": form, "preview": preview,
        "preview_token": token, "source": source,
        "breadcrumb": "MiVote Express", "breadcrumb_section": "Apresentações",
        "breadcrumb_section_url": "presentation_list",
    })
