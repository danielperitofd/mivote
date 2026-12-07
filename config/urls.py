from django.contrib import admin
from django.urls import include, path

from apps.core.views import health
from apps.core.views import landing, join_placeholder, pricing, stage_placeholder, participant_placeholder, results_placeholder, ceo_placeholder
from apps.tenants.views import select_tenant, workspace

urlpatterns = [
    path("", landing, name="landing"),
    path("participar/", join_placeholder, name="join"),
    path("planos/", pricing, name="pricing"),
    path("ao-vivo/", stage_placeholder, name="live_placeholder"),
    path("participante/", participant_placeholder, name="participant_placeholder"),
    path("resultados/", results_placeholder, name="results_placeholder"),
    path("ceo/", ceo_placeholder, name="ceo_placeholder"),
    path("presentations/", include("apps.presentations.urls")),
    path("health/", health, name="health"),
    path("workspace/", workspace, name="workspace"),
    path("workspace/select-tenant/", select_tenant, name="select_tenant"),
    path("accounts/", include("allauth.urls")),
    path("admin/", admin.site.urls),
]
