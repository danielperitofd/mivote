from django.contrib import admin
from django.urls import include, path

from apps.core.views import health, readiness, operational_details
from apps.core.views import landing, pricing, results_placeholder, ceo_placeholder
from apps.tenants.views import select_tenant, workspace
from apps.accounts.views import onboarding, my_account
from apps.billing.views import my_plan
from apps.live_sessions import views as live_views

urlpatterns = [
    path("", landing, name="landing"),
    path("participar/", live_views.join_entry, name="join"),
    path("s/<str:pin>/", live_views.join_by_pin, name="live_join"),
    path("s/<str:pin>/room/", live_views.room, name="live_room"),
    path("s/<str:pin>/vote/", live_views.vote, name="live_vote"),
    path("s/<str:pin>/status/", live_views.participant_status, name="live_participant_status"),
    path("live/", include("apps.live_sessions.urls")),
    path("planos/", pricing, name="pricing"),
    path("ao-vivo/", live_views.session_list, name="live_placeholder"),
    path("participante/", live_views.join_entry, name="participant_placeholder"),
    path("resultados/", results_placeholder, name="results_placeholder"),
    path("ceo/", ceo_placeholder, name="ceo_placeholder"),
    path("presentations/", include("apps.presentations.urls")),
    path("health/", health, name="health"),
    path("health/ready/", readiness, name="readiness"),
    path("health/details/", operational_details, name="operational_details"),
    path("workspace/", workspace, name="workspace"),
    path("workspace/select-tenant/", select_tenant, name="select_tenant"),
    path("primeiros-passos/", onboarding, name="onboarding"),
    path("minha-conta/", my_account, name="my_account"),
    path("meu-plano/", my_plan, name="my_plan"),
    path("accounts/", include("allauth.urls")),
    path("admin/", admin.site.urls),
]
