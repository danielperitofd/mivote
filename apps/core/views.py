from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from .health import operational_snapshot
from .observability import counters
from django.shortcuts import render
from django.views.decorators.http import require_GET


@require_GET
def health(request):
    response = JsonResponse({"status": "ok"})
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def readiness(request):
    snapshot = operational_snapshot()
    response = JsonResponse({"status": "ready" if snapshot["ready"] else "unavailable"},
                            status=200 if snapshot["ready"] else 503)
    response["Cache-Control"] = "no-store"
    return response


@login_required
@require_GET
def operational_details(request):
    if not request.user.is_staff or not request.user.is_superuser:
        raise PermissionDenied
    snapshot = operational_snapshot()
    snapshot["hourly_events"] = counters()
    if snapshot["database"]:
        from apps.live_sessions.models import LiveSession, Participant, Response
        snapshot["aggregate"] = {"active_sessions": LiveSession.objects.filter(state__in=["lobby", "open", "closed", "results", "correction", "podium"]).count(),
                                 "registered_participants": Participant.objects.count(),
                                 "recorded_responses": Response.objects.count()}
    response = JsonResponse(snapshot)
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def landing(request):
    from apps.billing.ceo import public_social_proofs
    from apps.billing.models import Plan
    return render(request, "public/landing.html", {
        "social_proofs": public_social_proofs(),
        "plans": Plan.objects.filter(is_active=True, is_published=True).prefetch_related("prices", "features__feature").order_by("display_order", "pk"),
    })


@require_GET
def pricing(request):
    from apps.billing.models import Plan
    return render(request, "public/pricing.html", {
        "plans": Plan.objects.filter(is_active=True).prefetch_related("prices", "features__feature").order_by("display_order", "pk"),
    })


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
