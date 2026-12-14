from django.contrib import admin
from django import forms
from django.db import transaction

from .models import CommercialAudit, Feature, Plan, PlanFeature, PlanPrice, TenantFeatureGrant, StripePriceReference
from .ceo_services import change_plan, change_price, change_plan_feature, add_plan_feature, change_grant


class AuditedModelForm(forms.ModelForm):
    audit_justification = forms.CharField(
        label="Justificativa administrativa", min_length=8, max_length=500,
        widget=forms.Textarea(attrs={"rows": 2}))

    class Meta:
        fields = "__all__"


class PlanAuditForm(AuditedModelForm):
    def clean(self):
        data = super().clean()
        if self.instance.code == "free" and not data.get("is_active"):
            raise forms.ValidationError("O plano Free deve permanecer ativo para novos workspaces.")
        return data


class GrantAuditForm(AuditedModelForm):
    def clean(self):
        data = super().clean()
        feature = data.get("feature")
        if data.get("enabled") and feature and not feature.is_implemented:
            raise forms.ValidationError("Não conceda uma funcionalidade ainda não implementada.")
        if not data.get("enabled") and data.get("limit") is not None:
            raise forms.ValidationError("Concessão desabilitada não pode ter limite.")
        return data


class AuditedAdmin(admin.ModelAdmin):
    form = AuditedModelForm

    def _snapshot(self, obj):
        return {field.name: str(getattr(obj, field.attname)) for field in obj._meta.concrete_fields if field.name not in {"created_at"}}

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        reason = form.cleaned_data["audit_justification"]
        if isinstance(obj, Plan) and change:
            change_plan(request.user, obj.pk, {key: getattr(obj, key) for key in
                ("name", "description", "display_order", "is_published", "is_active")}, reason)
            return
        if isinstance(obj, PlanPrice) and change:
            change_price(request.user, obj.pk, {"amount": obj.amount, "is_active": obj.is_active}, reason)
            return
        if isinstance(obj, PlanFeature):
            if change:
                change_plan_feature(request.user, obj.pk, {"enabled": obj.enabled, "limit": obj.limit}, reason)
            else:
                created = add_plan_feature(request.user, obj.plan_id, feature=obj.feature,
                                           enabled=obj.enabled, limit=obj.limit, justification=reason)
                obj.pk = created.pk
            return
        if isinstance(obj, TenantFeatureGrant):
            saved = change_grant(request.user, obj.tenant_id, obj.feature_id,
                                 enabled=obj.enabled, limit=obj.limit, justification=reason)
            obj.pk = saved.pk
            return
        before = self._snapshot(type(obj).objects.get(pk=obj.pk)) if change else {}
        super().save_model(request, obj, form, change)
        after = self._snapshot(obj)
        if before != after:
            CommercialAudit.objects.create(actor=request.user, model_name=obj._meta.label,
                                           object_key=str(obj.pk), operation="admin_change",
                                           justification=reason,
                                           before=before, after=after)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Plan)
class PlanAdmin(AuditedAdmin):
    form = PlanAuditForm
    list_display = ("code", "name", "is_published", "created_at")
    list_filter = ("is_published",)
    search_fields = ("code", "name")
    readonly_fields = ("created_at",)

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return (*super().get_readonly_fields(request, obj), "code") if obj else super().get_readonly_fields(request, obj)


@admin.register(Feature)
class FeatureAdmin(AuditedAdmin):
    list_display = ("code", "name")
    search_fields = ("code", "name")

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        return (*super().get_readonly_fields(request, obj), "code", "is_implemented")


@admin.register(PlanFeature)
class PlanFeatureAdmin(AuditedAdmin):
    list_display = ("plan", "feature", "enabled", "limit")
    list_filter = ("plan", "enabled")
    search_fields = ("plan__code", "feature__code")
    autocomplete_fields = ("plan", "feature")


@admin.register(TenantFeatureGrant)
class TenantFeatureGrantAdmin(AuditedAdmin):
    form = GrantAuditForm
    list_display = ("tenant", "feature", "enabled", "limit")
    search_fields = ("tenant__name", "feature__code")


@admin.register(PlanPrice)
class PlanPriceAdmin(AuditedAdmin):
    list_display = ("plan", "currency", "period", "amount", "is_active")
    list_filter = ("currency", "period", "is_active")

    def has_add_permission(self, request):
        return False


@admin.register(StripePriceReference)
class StripePriceReferenceAdmin(AuditedAdmin):
    list_display = ("local_price", "environment", "product_id", "price_id", "amount", "is_current")
    list_filter = ("environment", "is_current")
    readonly_fields = ("created_at",)

    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_staff and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return self.has_module_permission(request)

    def has_change_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return (*super().get_readonly_fields(request, obj), "local_price", "environment", "product_id",
                    "price_id", "currency", "period", "amount")
        return super().get_readonly_fields(request, obj)


@admin.register(CommercialAudit)
class CommercialAuditAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "model_name", "object_key")
    readonly_fields = ("actor", "model_name", "object_key", "before", "after", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
