"""Validated CEO forms; stable codes and technical feature flags are not editable here."""
from io import BytesIO
import warnings

from django import forms
from django.core.exceptions import ValidationError

from .models import Plan, PlanPrice, PlanFeature, SocialProof, Feature
from apps.tenants.models import Tenant


class ReasonForm(forms.Form):
    justification = forms.CharField(max_length=500, min_length=8, widget=forms.Textarea(attrs={"rows": 2}))


class TenantPlanForm(ReasonForm):
    plan = forms.ModelChoiceField(queryset=Plan.objects.filter(is_active=True))


class TenantStateForm(ReasonForm):
    is_active = forms.BooleanField(required=False)


class PlanForm(ReasonForm, forms.ModelForm):
    class Meta:
        model = Plan
        fields = ("name", "description", "display_order", "is_published", "is_active")

    def clean(self):
        data = super().clean()
        if self.instance.code == "free" and not data.get("is_active"):
            raise ValidationError("O plano Free deve permanecer ativo para novos workspaces.")
        return data


class PriceForm(ReasonForm, forms.ModelForm):
    class Meta:
        model = PlanPrice
        fields = ("amount", "is_active")


class PlanFeatureForm(ReasonForm, forms.ModelForm):
    class Meta:
        model = PlanFeature
        fields = ("enabled", "limit")


class AddPlanFeatureForm(ReasonForm):
    feature = forms.ModelChoiceField(queryset=Feature.objects.all().order_by("name"))
    enabled = forms.BooleanField(required=False)
    limit = forms.IntegerField(required=False, min_value=0, max_value=1_000_000)

    def clean(self):
        data = super().clean()
        if not data.get("enabled") and data.get("limit") is not None:
            raise ValidationError("Recurso desabilitado não pode ter limite.")
        return data


class GrantForm(ReasonForm):
    enabled = forms.BooleanField(required=False)
    limit = forms.IntegerField(required=False, min_value=0, max_value=1_000_000)

    def clean(self):
        data = super().clean()
        if not data.get("enabled") and data.get("limit") is not None:
            raise ValidationError("Uma concessão desabilitada não pode ter limite.")
        return data


def validated_logo(upload):
    if upload.size > 256 * 1024 or upload.size == 0:
        raise ValidationError("A logomarca deve ter até 256 KB.")
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as exc:
        raise ValidationError("Processamento de imagens indisponível neste ambiente.") from exc
    data = upload.read(256 * 1024 + 1)
    if len(data) > 256 * 1024 or len(data) != upload.size:
        raise ValidationError("A logomarca deve ter até 256 KB e estar completa.")
    if not (data.startswith(b"\x89PNG\r\n\x1a\n") or
            (data.startswith(b"RIFF") and data[8:12] == b"WEBP")):
        raise ValidationError("Use PNG ou WebP válido. SVG não é aceito.")
    if data.startswith(b"\x89PNG\r\n\x1a\n") and not data.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82"):
        raise ValidationError("Arquivo PNG incompleto.")
    if data.startswith(b"RIFF") and int.from_bytes(data[4:8], "little") + 8 != len(data):
        raise ValidationError("Arquivo WebP incompleto.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=("PNG", "WEBP")) as verification:
                verification.verify()
            with Image.open(BytesIO(data), formats=("PNG", "WEBP")) as source:
                if source.format not in {"PNG", "WEBP"} or getattr(source, "is_animated", False) or getattr(source, "n_frames", 1) != 1:
                    raise ValidationError("Use PNG ou WebP estático.")
                width, height = source.size
                if not (1 <= width <= 2000 and 1 <= height <= 2000 and width * height <= 4_000_000):
                    raise ValidationError("A logomarca deve ter até 2000 × 2000 pixels.")
                source.load()
                image = source.convert("RGBA" if "A" in source.getbands() or "transparency" in source.info else "RGB")
                output = BytesIO()
                image.save(output, format="PNG", optimize=True)
                processed = output.getvalue()
                if len(processed) > 1024 * 1024:
                    raise ValidationError("A imagem processada excede 1 MB.")
                return processed, "image/png"
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValidationError("Arquivo de imagem corrompido ou incompleto.") from exc


class SocialProofForm(ReasonForm, forms.ModelForm):
    tenant = forms.ModelChoiceField(queryset=Tenant.objects.all())
    logo = forms.FileField(required=False)
    display_order = forms.IntegerField(required=False, min_value=0, max_value=32767, initial=0)

    class Meta:
        model = SocialProof
        fields = ("tenant", "public_name", "website", "category", "display_order", "authorization_reference")

    def clean_logo(self):
        upload = self.cleaned_data.get("logo")
        if upload:
            self.logo_bytes, self.logo_mime = validated_logo(upload)
        elif not self.instance.pk or not self.instance.logo_data:
            raise ValidationError("Envie a logomarca institucional autorizada.")
        return upload

    def clean_display_order(self):
        return self.cleaned_data.get("display_order") or 0
