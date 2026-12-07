"""Provisionamento de espaço pessoal; não aceita tenant, papel ou plano do cliente."""

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction

from apps.billing.models import Plan

from .models import Membership, Tenant


@transaction.atomic
def provision_personal_tenant(user):
    if not user.pk:
        raise PermissionDenied("Conta não elegível para provisionamento automático")

    # Serializa requisições concorrentes para o mesmo usuário no PostgreSQL.
    user = get_user_model()._default_manager.select_for_update().get(pk=user.pk)
    if user.is_active is not True or user.is_staff or user.is_superuser:
        raise PermissionDenied("Conta não elegível para provisionamento automático")
    if not EmailAddress.objects.filter(
        user=user, email__iexact=user.email, verified=True,
    ).exists():
        raise PermissionDenied("E-mail não verificado")

    # Plan.code e Tenant.personal_owner têm UNIQUE no banco. get_or_create
    # resolve a corrida de criação; o bloqueio acima serializa o mesmo usuário.
    plan, _ = Plan.objects.get_or_create(
        code="free", defaults={"name": "Free", "is_published": True},
    )
    tenant, created = Tenant.objects.get_or_create(
        personal_owner=user,
        defaults={"name": "Espaço pessoal", "slug": f"personal-{user.pk.hex}", "plan": plan},
    )
    if not tenant.is_active:
        raise PermissionDenied("Tenant suspenso")
    if Membership.objects.filter(
        tenant=tenant, role=Membership.Role.OWNER,
    ).exclude(user=user).exists():
        raise PermissionDenied("Proprietário pessoal inconsistente")
    if created:
        membership = Membership.objects.create(
            tenant=tenant, user=user, role=Membership.Role.OWNER,
        )
    else:
        membership = Membership.objects.filter(tenant=tenant, user=user).first()
        if membership is None:
            raise PermissionDenied("Associação pessoal removida: regularização administrativa necessária")
    if not membership.is_active or membership.role != Membership.Role.OWNER:
        raise PermissionDenied("Associação pessoal requer regularização administrativa")
    if tenant.plan_id is None:
        tenant.plan = plan
        tenant.save(update_fields=["plan"])
    return tenant
