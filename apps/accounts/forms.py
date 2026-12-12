from allauth.account.forms import SignupForm
from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import CustomerProfile


class MiVoteSignupForm(SignupForm):
    first_name = forms.CharField(label="Nome", max_length=150)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        version = getattr(settings, "MIVOTE_LEGAL_VERSION", "")
        terms = getattr(settings, "MIVOTE_LEGAL_TERMS_URL", "")
        privacy = getattr(settings, "MIVOTE_LEGAL_PRIVACY_URL", "")
        if version and terms and privacy:
            self.fields["legal_acceptance"] = forms.BooleanField(label="Li e aceito os Termos de Uso e o Aviso de Privacidade")

    def clean_first_name(self):
        name = " ".join(self.cleaned_data["first_name"].split())
        if not name:
            raise ValidationError("Informe seu nome.")
        return name

    @transaction.atomic
    def save(self, request):
        user = super().save(request)
        user.first_name = self.cleaned_data["first_name"]
        user.save(update_fields=["first_name"])
        profile, _ = CustomerProfile.objects.get_or_create(user=user)
        if self.cleaned_data.get("legal_acceptance"):
            profile.accepted_legal_version = settings.MIVOTE_LEGAL_VERSION
            profile.accepted_legal_at = timezone.now()
            profile.save(update_fields=["accepted_legal_version", "accepted_legal_at"])
        return user


class ProfileForm(forms.ModelForm):
    class Meta:
        model = CustomerProfile
        fields = ("display_name", "organization", "purpose")
        labels = {"display_name": "Nome de exibição", "organization": "Instituição ou organização (opcional)", "purpose": "Finalidade de uso"}
        widgets = {"display_name": forms.TextInput(attrs={"autocomplete": "name"})}


class OnboardingProfileForm(ProfileForm):
    class Meta(ProfileForm.Meta):
        fields = ("display_name", "organization")
