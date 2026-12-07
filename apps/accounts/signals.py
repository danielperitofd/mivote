from allauth.account.signals import user_logged_in
from allauth.account.models import EmailAddress
from django.core.exceptions import PermissionDenied
from django.dispatch import receiver

from apps.tenants.services import provision_personal_tenant


@receiver(user_logged_in, dispatch_uid="mivote_provision_verified_login")
def provision_after_verified_login(request, user, **kwargs):
    if user.is_staff or user.is_superuser or not user.is_active:
        return
    if EmailAddress.objects.filter(user=user, email__iexact=user.email, verified=True).exists():
        try:
            provision_personal_tenant(user)
        except PermissionDenied:
            # Login permanece possível; o acesso ao tenant é negado até
            # regularização administrativa da suspensão/inconsistência.
            pass
