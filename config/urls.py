from django.contrib import admin
from django.urls import include, path

from apps.core.views import health
from apps.tenants.views import select_tenant, workspace

urlpatterns = [
    path("health/", health, name="health"),
    path("workspace/", workspace, name="workspace"),
    path("workspace/select-tenant/", select_tenant, name="select_tenant"),
    path("accounts/", include("allauth.urls")),
    path("admin/", admin.site.urls),
]
