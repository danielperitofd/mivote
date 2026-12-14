from django.contrib import admin
from django.urls import include, path

from apps.core.views import health, readiness, operational_details
from apps.core.views import landing, pricing, results_placeholder
from apps.billing import ceo as ceo_views
from apps.tenants.views import select_tenant, workspace
from apps.accounts.views import onboarding, my_account
from apps.billing.views import my_plan
from apps.billing import payment_views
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
    path("ceo/", ceo_views.dashboard, name="ceo_placeholder"),
    path("ceo/clients/", ceo_views.clients, name="ceo_clients"),
    path("ceo/users/", ceo_views.users, name="ceo_users"),
    path("ceo/clients/<uuid:tenant_id>/", ceo_views.client_detail, name="ceo_client_detail"),
    path("ceo/clients/<uuid:tenant_id>/change/", ceo_views.client_change, name="ceo_client_change"),
    path("ceo/clients/<uuid:tenant_id>/grants/<int:feature_id>/", ceo_views.grant_change, name="ceo_grant_change"),
    path("ceo/catalog/", ceo_views.catalog, name="ceo_catalog"),
    path("ceo/catalog/<int:plan_id>/", ceo_views.plan_detail, name="ceo_plan_detail"),
    path("ceo/catalog/<int:plan_id>/features/add/", ceo_views.catalog_add_feature, name="ceo_catalog_add_feature"),
    path("ceo/catalog/<str:kind>/<int:row_id>/change/", ceo_views.catalog_change, name="ceo_catalog_change"),
    path("ceo/finance/", ceo_views.finance, name="ceo_finance"),
    path("ceo/operations/", ceo_views.operations, name="ceo_operations"),
    path("ceo/audit/", ceo_views.audit, name="ceo_audit"),
    path("ceo/social/", ceo_views.social, name="ceo_social"),
    path("ceo/social/create/", ceo_views.social_create, name="ceo_social_create"),
    path("ceo/social/<int:proof_id>/change/", ceo_views.social_change, name="ceo_social_change"),
    path("social/logo/<int:proof_id>/", ceo_views.social_logo, name="social_logo"),
    path("presentations/", include("apps.presentations.urls")),
    path("health/", health, name="health"),
    path("health/ready/", readiness, name="readiness"),
    path("health/details/", operational_details, name="operational_details"),
    path("workspace/", workspace, name="workspace"),
    path("workspace/select-tenant/", select_tenant, name="select_tenant"),
    path("primeiros-passos/", onboarding, name="onboarding"),
    path("minha-conta/", my_account, name="my_account"),
    path("meu-plano/", my_plan, name="my_plan"),
    path("meu-plano/contratar/", payment_views.checkout, name="billing_checkout"),
    path("meu-plano/portal/", payment_views.customer_portal, name="billing_portal"),
    path("integrations/stripe/webhook/", payment_views.stripe_webhook, name="stripe_webhook"),
    path("accounts/", include("allauth.urls")),
    path("admin/", admin.site.urls),
]
