from django.urls import path

from . import views, analytics_views


urlpatterns = [
    path("", views.session_list, name="live_list"),
    path("analytics/", analytics_views.dashboard, name="live_analytics"),
    path("analytics/<uuid:session_id>/pdf/", analytics_views.export_pdf, name="live_analytics_pdf"),
    path("analytics/<uuid:session_id>/xlsx/", analytics_views.export_xlsx, name="live_analytics_xlsx"),
    path("new/<uuid:presentation_id>/", views.session_create, name="live_create"),
    path("quiz/presentation/<uuid:presentation_id>/report/", views.presentation_quiz_report, name="presentation_quiz_report"),
    path("<uuid:session_id>/", views.control, name="live_control"),
    path("<uuid:session_id>/action/<str:action>/", views.control_action, name="live_action"),
    path("<uuid:session_id>/configure/", views.control_configure, name="live_configure"),
    path("<uuid:session_id>/stage/", views.stage, name="live_stage"),
    path("<uuid:session_id>/quiz-report/", views.quiz_report, name="live_quiz_report"),
    path("<uuid:session_id>/status/", views.presenter_status, name="live_presenter_status"),
]
