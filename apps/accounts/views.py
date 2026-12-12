from allauth.account.models import EmailAddress
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from apps.tenants.services import provision_personal_tenant
from apps.billing.entitlements import feature_limit
from .forms import ProfileForm, OnboardingProfileForm
from .models import CustomerProfile


def _verified(request):
    user = request.user
    if not user.is_active or not EmailAddress.objects.filter(user=user, email__iexact=user.email, verified=True).exists():
        raise PermissionDenied("Confirme seu e-mail para continuar.")


@login_required
@require_http_methods(["GET", "POST"])
def onboarding(request):
    _verified(request)
    tenant = provision_personal_tenant(request.user)
    profile = CustomerProfile.objects.filter(user=request.user).first()
    if profile is None or profile.completed_at:
        return redirect("workspace")
    if profile.paused_at:
        profile.paused_at = None
        profile.save(update_fields=["paused_at"])
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "pause":
            profile.paused_at = timezone.now()
            profile.save(update_fields=["paused_at"])
            return redirect("workspace")
        if action == "skip" and profile.step < 3:
            profile.step += 1
            profile.save(update_fields=["step"])
            return redirect("onboarding")
        if action == "finish":
            profile.completed_at = timezone.now()
            profile.save(update_fields=["completed_at"])
            return redirect("workspace")
        if profile.step == 1:
            form = OnboardingProfileForm(request.POST, instance=profile)
            if form.is_valid():
                profile = form.save(commit=False)
                profile.step = 2
                profile.save()
                return redirect("onboarding")
        elif profile.step == 2:
            purpose = request.POST.get("purpose", "")
            if purpose in CustomerProfile.Purpose.values:
                profile.purpose = purpose
                profile.step = 3
                profile.save(update_fields=["purpose", "step"])
                return redirect("onboarding")
            messages.error(request, "Escolha uma finalidade para continuar ou pule esta etapa.")
        elif profile.step == 3:
            profile.completed_at = timezone.now()
            profile.save(update_fields=["completed_at"])
            target = request.POST.get("target")
            if target in ("quiz", "survey"):
                return redirect(reverse("presentation_create") + f"?kind={target}")
            return redirect("workspace")
    else:
        form = OnboardingProfileForm(instance=profile)
    return render(request, "accounts/onboarding.html", {
        "profile": profile, "form": form if profile.step == 1 else None,
        "purposes": CustomerProfile.Purpose.choices,
        "tenant": tenant, "can_import": feature_limit(tenant, "bulk_question_import")[0],
        "breadcrumb": "Primeiros passos", "nav_active": "account",
    })


@login_required
@require_http_methods(["GET", "POST"])
def my_account(request):
    _verified(request)
    profile, _ = CustomerProfile.objects.get_or_create(
        user=request.user, defaults={"completed_at": timezone.now()},
    )
    form = ProfileForm(request.POST or None, instance=profile)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Perfil atualizado.")
        return redirect("my_account")
    return render(request, "accounts/profile.html", {
        "form": form, "profile": profile, "breadcrumb": "Minha conta", "nav_active": "account",
    })
