from django.contrib import admin

from .models import CommercialAudit, Feature, Plan, PlanFeature, PlanPrice, TenantFeatureGrant


class AuditedAdmin(admin.ModelAdmin):
    def _snapshot(self, obj):
        return {field.name: str(getattr(obj, field.attname)) for field in obj._meta.concrete_fields if field.name not in {"created_at"}}

    def save_model(self, request, obj, form, change):
        before = self._snapshot(type(obj).objects.get(pk=obj.pk)) if change else {}
        super().save_model(request, obj, form, change)
        after = self._snapshot(obj)
        if before != after:
            CommercialAudit.objects.create(actor=request.user, model_name=obj._meta.label,
                                           object_key=str(obj.pk), before=before, after=after)

    def delete_model(self, request, obj):
        CommercialAudit.objects.create(actor=request.user, model_name=obj._meta.label,
                                       object_key=str(obj.pk), before=self._snapshot(obj), after={})
        super().delete_model(request, obj)


@admin.register(Plan)
class PlanAdmin(AuditedAdmin):
    list_display = ("code", "name", "is_published", "created_at")
    list_filter = ("is_published",)
    search_fields = ("code", "name")
    readonly_fields = ("created_at",)


@admin.register(Feature)
class FeatureAdmin(AuditedAdmin):
    list_display = ("code", "name")
    search_fields = ("code", "name")


@admin.register(PlanFeature)
class PlanFeatureAdmin(AuditedAdmin):
    list_display = ("plan", "feature", "enabled", "limit")
    list_filter = ("plan", "enabled")
    search_fields = ("plan__code", "feature__code")
    autocomplete_fields = ("plan", "feature")


@admin.register(TenantFeatureGrant)
class TenantFeatureGrantAdmin(AuditedAdmin):
    list_display = ("tenant", "feature", "enabled", "limit")
    search_fields = ("tenant__name", "feature__code")


@admin.register(PlanPrice)
class PlanPriceAdmin(AuditedAdmin):
    list_display = ("plan", "currency", "period", "amount", "is_active")
    list_filter = ("currency", "period", "is_active")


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
