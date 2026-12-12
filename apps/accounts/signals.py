from allauth.account.signals import user_logged_in, user_signed_up
from allauth.account.models import EmailAddress
from django.core.exceptions import PermissionDenied
from django.dispatch import receiver

from apps.tenants.services import provision_personal_tenant
from .models import CustomerProfile


@receiver(user_signed_up, dispatch_uid="mivote_new_customer_onboarding")
def create_customer_profile(request, user, **kwargs):
    if user.is_active and not user.is_staff and not user.is_superuser:
        CustomerProfile.objects.get_or_create(user=user)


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
