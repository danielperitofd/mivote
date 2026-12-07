from django.core.exceptions import PermissionDenied
from django.http import Http404

from apps.tenants.access import tenant_for_user
from apps.tenants.models import Membership

from .models import Choice, Presentation, Question


WRITE_ROLES = [Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.PRESENTER]


def active_tenant(request, *, write=False):
    tenant_id = request.session.get("active_tenant_id")
    if not tenant_id:
        raise Http404
    return tenant_for_user(request.user, tenant_id, roles=WRITE_ROLES if write else None)


def presentation_for_request(request, presentation_id, *, write=False):
    tenant = active_tenant(request, write=write)
    try:
        return Presentation.objects.get(pk=presentation_id, tenant=tenant)
    except (Presentation.DoesNotExist, ValueError, TypeError):
        raise Http404 from None


def question_for_request(request, presentation_id, question_id, *, write=False):
    presentation = presentation_for_request(request, presentation_id, write=write)
    try:
        return presentation.questions.get(pk=question_id)
    except (Question.DoesNotExist, ValueError, TypeError):
        raise Http404 from None


def choice_for_request(request, presentation_id, question_id, choice_id, *, write=False):
    question = question_for_request(request, presentation_id, question_id, write=write)
    try:
        return question.choices.get(pk=choice_id)
    except (Choice.DoesNotExist, ValueError, TypeError):
        raise Http404 from None
