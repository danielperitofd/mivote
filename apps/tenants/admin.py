from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db.models import F

from .models import Membership, Tenant


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "personal_owner", "plan", "is_active", "created_at")
    list_filter = ("is_active", "plan")
    search_fields = ("name", "slug", "personal_owner__email")
    readonly_fields = ("id", "created_at")
    autocomplete_fields = ("personal_owner", "plan")

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        return (*fields, "plan", "is_active") if obj else fields


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "tenant", "role", "is_active", "created_at")
    list_filter = ("role", "is_active")
    search_fields = ("user__email", "tenant__name")
    readonly_fields = ("id", "created_at")
    autocomplete_fields = ("user", "tenant")

    @staticmethod
    def _is_personal_owner(membership):
        return membership.tenant.personal_owner_id == membership.user_id

    def has_delete_permission(self, request, obj=None):
        if obj is not None and self._is_personal_owner(obj):
            return False
        return super().has_delete_permission(request, obj)

    def delete_model(self, request, obj):
        if self._is_personal_owner(obj):
            raise PermissionDenied("Suspenda a associação; não exclua o proprietário pessoal")
        return super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        if queryset.filter(tenant__personal_owner_id=F("user_id")).exists():
            # A seleção em lote não pode apagar a associação do proprietário.
            raise PermissionDenied("A seleção contém proprietário pessoal; suspenda a associação")
        return super().delete_queryset(request, queryset)
