import hashlib
import hmac

from django.http import Http404

from apps.presentations.access import active_tenant

from .models import LiveSession, Participant


def presenter_session(request, session_id):
    tenant = active_tenant(request, write=True)
    try:
        return LiveSession.objects.select_related("presentation", "current_question").get(pk=session_id, tenant=tenant)
    except (LiveSession.DoesNotExist, ValueError, TypeError):
        raise Http404 from None


def browser_participant(request, live):
    identity = request.session.get(f"live_participant_{live.pk}")
    if not isinstance(identity, dict):
        raise Http404
    try:
        participant = Participant.objects.get(pk=identity.get("id"), session=live, state=Participant.State.JOINED)
    except (Participant.DoesNotExist, ValueError, TypeError):
        raise Http404 from None
    digest = hashlib.sha256(str(identity.get("token", "")).encode()).hexdigest()
    if not hmac.compare_digest(digest, participant.identity_hash):
        raise Http404
    return participant
