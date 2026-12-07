from django.core.exceptions import PermissionDenied
from django.http import Http404

from .models import Membership, Tenant


def tenant_for_user(user, tenant_id, roles=None):
    """Resolve IDs only within active memberships; never trust a client-selected tenant."""
    if not user.is_authenticated or not user.is_active:
        raise PermissionDenied
    membership = Membership.objects.filter(
        user=user, tenant_id=tenant_id, is_active=True, tenant__is_active=True,
    )
    if roles is not None:
        membership = membership.filter(role__in=roles)
    membership = membership.select_related("tenant").first()
    if membership is None or (
        membership.tenant.personal_owner_id is not None
        and (membership.tenant.personal_owner_id == user.pk) != (membership.role == Membership.Role.OWNER)
    ):
        raise Http404
    if membership.tenant.personal_owner_id is not None:
        owner_links = Membership.objects.filter(tenant=membership.tenant, role=Membership.Role.OWNER)
        if (
            not owner_links.filter(user_id=membership.tenant.personal_owner_id, is_active=True).exists()
            or owner_links.exclude(user_id=membership.tenant.personal_owner_id).exists()
        ):
            raise Http404
    return membership.tenant
