"""Atomic administrative mutations using the existing catalogue and audit."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.tenants.models import Tenant
from .models import CommercialAudit, Plan, PlanPrice, PlanFeature, TenantFeatureGrant, SocialProof, Feature


def _audit(actor, obj, operation, justification, before, after):
    CommercialAudit.objects.create(actor=actor, model_name=obj._meta.label, object_key=str(obj.pk),
                                   operation=operation, justification=justification,
                                   before=before, after=after)


@transaction.atomic
def change_tenant(actor, tenant_id, *, plan=None, is_active=None, justification):
    tenant = Tenant.objects.select_for_update().get(pk=tenant_id)
    before = {"plan_id": tenant.plan_id, "is_active": tenant.is_active}
    if plan is not None:
        if not Plan.objects.filter(pk=plan.pk, is_active=True).exists():
            raise ValidationError("Selecione um plano ativo.")
        tenant.plan = plan
    if is_active is not None:
        tenant.is_active = is_active
    after = {"plan_id": tenant.plan_id, "is_active": tenant.is_active}
    if before != after:
        tenant.save(update_fields=["plan", "is_active"])
        _audit(actor, tenant, "tenant_change", justification, before, after)
    return tenant


@transaction.atomic
def change_plan(actor, plan_id, values, justification):
    plan = Plan.objects.select_for_update().get(pk=plan_id)
    before = {key: getattr(plan, key) for key in values}
    for key, value in values.items():
        setattr(plan, key, value)
    if plan.code == "free" and not plan.is_active:
        raise ValidationError("O plano Free deve permanecer ativo.")
    plan.full_clean()
    plan.save(update_fields=list(values))
    after = {key: getattr(plan, key) for key in values}
    if before != after:
        _audit(actor, plan, "plan_change", justification, before, after)
    return plan


@transaction.atomic
def change_price(actor, price_id, values, justification):
    price = PlanPrice.objects.select_for_update().get(pk=price_id)
    before = {key: str(getattr(price, key)) for key in values}
    for key, value in values.items():
        setattr(price, key, value)
    price.full_clean()
    price.save(update_fields=list(values))
    after = {key: str(getattr(price, key)) for key in values}
    if before != after:
        _audit(actor, price, "price_change", justification, before, after)
    return price


@transaction.atomic
def change_plan_feature(actor, row_id, values, justification):
    # Tenant locks serialize catalogue quota changes with quota-consuming writes.
    identity = PlanFeature.objects.only("plan_id").get(pk=row_id)
    for pk in Tenant.objects.filter(plan_id=identity.plan_id).order_by("pk").values_list("pk", flat=True):
        Tenant.objects.select_for_update().get(pk=pk)
    row = PlanFeature.objects.select_for_update().get(pk=row_id, plan_id=identity.plan_id)
    before = {"enabled": row.enabled, "limit": row.limit}
    for key, value in values.items():
        setattr(row, key, value)
    if not row.enabled:
        row.limit = None
    row.full_clean()
    row.save(update_fields=["enabled", "limit"])
    after = {"enabled": row.enabled, "limit": row.limit}
    if before != after:
        _audit(actor, row, "feature_change", justification, before, after)
    return row


@transaction.atomic
def add_plan_feature(actor, plan_id, *, feature, enabled, limit, justification):
    plan = Plan.objects.get(pk=plan_id)
    for pk in Tenant.objects.filter(plan_id=plan_id).order_by("pk").values_list("pk", flat=True):
        Tenant.objects.select_for_update().get(pk=pk)
    Feature.objects.select_for_update().get(pk=feature.pk)
    if PlanFeature.objects.filter(plan=plan, feature=feature).exists():
        raise ValidationError("A funcionalidade já está associada a este plano.")
    row = PlanFeature(plan=plan, feature=feature, enabled=enabled, limit=limit if enabled else None)
    row.full_clean()
    row.save()
    _audit(actor, row, "feature_association", justification, {},
           {"plan_id": plan.pk, "feature_id": feature.pk, "enabled": row.enabled, "limit": row.limit})
    return row


@transaction.atomic
def change_grant(actor, tenant_id, feature_id, *, enabled, limit, justification):
    tenant = Tenant.objects.select_for_update().get(pk=tenant_id)
    feature = Feature.objects.get(pk=feature_id)
    if enabled and not feature.is_implemented:
        raise ValidationError("Esta funcionalidade ainda não está implementada.")
    grant, _ = TenantFeatureGrant.objects.select_for_update().get_or_create(
        tenant=tenant, feature=feature, defaults={"enabled": False})
    before = {"enabled": grant.enabled, "limit": grant.limit}
    grant.enabled = enabled
    grant.limit = limit if enabled else None
    grant.full_clean()
    grant.save(update_fields=["enabled", "limit"])
    after = {"enabled": grant.enabled, "limit": grant.limit}
    if before != after:
        _audit(actor, grant, "grant_change", justification, before, after)
    return grant


@transaction.atomic
def save_social_proof(actor, form):
    if form.instance.pk:
        row = SocialProof.objects.select_for_update().get(pk=form.instance.pk)
        before = {"status": row.status, "authorized": row.authorized, "visible": row.is_visible,
                  "public_name": row.public_name, "tenant_id": str(row.tenant_id)}
    else:
        row = SocialProof()
        before = {}
    for field in ("tenant", "public_name", "website", "category", "display_order", "authorization_reference"):
        setattr(row, field, form.cleaned_data[field])
    if hasattr(form, "logo_bytes"):
        row.logo_data = form.logo_bytes
        row.logo_mime = form.logo_mime
        row.logo_processed = True
    row.full_clean(exclude=["logo_data"])
    row.save()
    after = {"status": row.status, "authorized": row.authorized, "visible": row.is_visible,
             "public_name": row.public_name, "tenant_id": str(row.tenant_id)}
    _audit(actor, row, "social_candidate", form.cleaned_data["justification"], before, after)
    return row


@transaction.atomic
def set_social_proof_state(actor, proof_id, action, justification):
    row = SocialProof.objects.select_for_update().get(pk=proof_id)
    before = {"status": row.status, "authorized": row.authorized, "visible": row.is_visible}
    if action == "review" and row.status == SocialProof.Status.CANDIDATE:
        row.status = SocialProof.Status.REVIEW
    elif action == "approve" and row.status == SocialProof.Status.REVIEW:
        if not row.authorization_reference or not row.logo_data or not row.logo_processed:
            raise ValidationError("Registre a autorização de marca e a logomarca antes de aprovar.")
        row.status = SocialProof.Status.APPROVED
        row.authorized = True
        row.is_visible = True
        row.authorized_at = timezone.now()
        row.approved_at = timezone.now()
        row.approved_by = actor
    elif action == "revoke":
        row.status = SocialProof.Status.REVOKED
        row.authorized = False
        row.is_visible = False
        row.authorization_reference = ""
        row.authorized_at = None
    else:
        raise ValidationError("Transição de prova social inválida.")
    row.save()
    after = {"status": row.status, "authorized": row.authorized, "visible": row.is_visible}
    _audit(actor, row, f"social_{action}", justification, before, after)
    return row
