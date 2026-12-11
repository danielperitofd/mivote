from django.contrib import admin

from .models import Feature, Plan, PlanFeature, TenantFeatureGrant


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_published", "created_at")
    list_filter = ("is_published",)
    search_fields = ("code", "name")
    readonly_fields = ("created_at",)


@admin.register(Feature)
class FeatureAdmin(admin.ModelAdmin):
    list_display = ("code", "name")
    search_fields = ("code", "name")


@admin.register(PlanFeature)
class PlanFeatureAdmin(admin.ModelAdmin):
    list_display = ("plan", "feature", "enabled", "limit")
    list_filter = ("plan", "enabled")
    search_fields = ("plan__code", "feature__code")
    autocomplete_fields = ("plan", "feature")


@admin.register(TenantFeatureGrant)
class TenantFeatureGrantAdmin(admin.ModelAdmin):
    list_display = ("tenant", "feature", "enabled", "limit")
    search_fields = ("tenant__name", "feature__code")
