from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET


@require_GET
def health(request):
    return JsonResponse({"status": "ok"})


@require_GET
def landing(request):
    return render(request, "public/landing.html")


@require_GET
def pricing(request):
    return render(request, "public/pricing.html")


@require_GET
def join_placeholder(request):
    return render(request, "placeholders/join.html")


@login_required
@require_GET
def stage_placeholder(request):
    return render(request, "placeholders/stage.html")


@require_GET
def participant_placeholder(request):
    return render(request, "placeholders/participant.html")


@login_required
@require_GET
def results_placeholder(request):
    return render(request, "placeholders/results.html")


@login_required
@require_GET
def ceo_placeholder(request):
    if not request.user.is_staff or not request.user.is_superuser:
        raise PermissionDenied
    return render(request, "placeholders/ceo.html")
