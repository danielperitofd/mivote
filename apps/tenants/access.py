from django.core.exceptions import PermissionDenied
from django.http import Http404

from .models import Membership, Tenant


def tenant_for_user(user, tenant_id, roles=None):
    """Resolve IDs only within active memberships; never trust a client-selected tenant."""
    if not user.is_authenticated:
        raise PermissionDenied
    membership = Membership.objects.filter(
        user=user, tenant_id=tenant_id, is_active=True, tenant__is_active=True,
    )
    if roles is not None:
        membership = membership.filter(role__in=roles)
    if not membership.exists():
        raise Http404
    return Tenant.objects.get(pk=tenant_id)
