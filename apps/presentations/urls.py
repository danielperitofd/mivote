from django.urls import path

from . import views

urlpatterns = [
    path("", views.presentation_list, name="presentation_list"),
    path("new/", views.presentation_create, name="presentation_create"),
    path("import/", views.presentation_import, name="presentation_import"),
    path("<uuid:presentation_id>/import/", views.presentation_import, name="presentation_import_existing"),
    path("<uuid:presentation_id>/", views.presentation_editor, name="presentation_editor"),
    path("<uuid:presentation_id>/update/", views.presentation_update, name="presentation_update"),
    path("<uuid:presentation_id>/delete/", views.presentation_delete, name="presentation_delete"),
    path("<uuid:presentation_id>/duplicate/", views.presentation_duplicate, name="presentation_duplicate"),
    path("<uuid:presentation_id>/ready/", views.presentation_ready, name="presentation_ready"),
    path("<uuid:presentation_id>/questions/new/", views.question_create, name="question_create"),
    path("<uuid:presentation_id>/questions/reorder/", views.question_reorder, name="question_reorder"),
    path("<uuid:presentation_id>/questions/<uuid:question_id>/update/", views.question_update, name="question_update"),
    path("<uuid:presentation_id>/questions/<uuid:question_id>/save-content/", views.question_save_content, name="question_save_content"),
    path("<uuid:presentation_id>/questions/<uuid:question_id>/duplicate/", views.question_duplicate, name="question_duplicate"),
    path("<uuid:presentation_id>/questions/<uuid:question_id>/delete/", views.question_delete, name="question_delete"),
    path("<uuid:presentation_id>/questions/<uuid:question_id>/move/", views.question_move, name="question_move"),
    path("<uuid:presentation_id>/questions/<uuid:question_id>/choices/new/", views.choice_create, name="choice_create"),
    path("<uuid:presentation_id>/questions/<uuid:question_id>/choices/reorder/", views.choice_reorder, name="choice_reorder"),
    path("<uuid:presentation_id>/questions/<uuid:question_id>/choices/<uuid:choice_id>/update/", views.choice_update, name="choice_update"),
    path("<uuid:presentation_id>/questions/<uuid:question_id>/choices/<uuid:choice_id>/delete/", views.choice_delete, name="choice_delete"),
    path("<uuid:presentation_id>/questions/<uuid:question_id>/choices/<uuid:choice_id>/move/", views.choice_move, name="choice_move"),
]
