"""Validated CEO forms; stable codes and technical feature flags are not editable here."""
import struct
import zlib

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
    data = upload.read()
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 33 and data[12:16] == b"IHDR":
        width, height = struct.unpack(">II", data[16:24])
        if data[24] != 8 or data[25] not in {2, 6}:
            raise ValidationError("Use PNG RGB ou RGBA de 8 bits.")
        position, image_bytes, ended = 8, bytearray(), False
        while position + 12 <= len(data):
            size = struct.unpack(">I", data[position:position + 4])[0]
            end = position + 12 + size
            if end > len(data):
                raise ValidationError("Arquivo PNG incompleto.")
            tag = data[position + 4:position + 8]
            body = data[position + 8:position + 8 + size]
            crc = struct.unpack(">I", data[end - 4:end])[0]
            if zlib.crc32(tag + body) & 0xFFFFFFFF != crc:
                raise ValidationError("Arquivo PNG corrompido.")
            if tag == b"IDAT":
                image_bytes.extend(body)
            if tag == b"IEND":
                ended = end == len(data)
                break
            position = end
        if not ended or not image_bytes:
            raise ValidationError("Arquivo PNG incompleto.")
        expected = height * (1 + width * (4 if data[25] == 6 else 3))
        if expected > 20_000_000:
            raise ValidationError("Imagem muito grande para processamento.")
        try:
            decoder = zlib.decompressobj()
            pixels = decoder.decompress(bytes(image_bytes), expected + 1)
            if len(pixels) != expected or not decoder.eof or decoder.unused_data:
                raise ValueError
        except (zlib.error, ValueError) as exc:
            raise ValidationError("Dados PNG inválidos.") from exc
        mime = "image/png"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
        if int.from_bytes(data[4:8], "little") + 8 != len(data):
            raise ValidationError("Arquivo WebP incompleto.")
        if int.from_bytes(data[16:20], "little") + 20 > len(data):
            raise ValidationError("Arquivo WebP incompleto.")
        position, has_image = 12, False
        while position + 8 <= len(data):
            tag = data[position:position + 4]
            size = int.from_bytes(data[position + 4:position + 8], "little")
            position += 8 + size + (size % 2)
            if position > len(data) or tag in {b"ANIM", b"ANMF"}:
                raise ValidationError("Arquivo WebP inválido ou animado.")
            has_image |= tag in {b"VP8 ", b"VP8L"}
        if position != len(data) or not has_image:
            raise ValidationError("Arquivo WebP incompleto.")
        if data[12:16] == b"VP8X":
            width = 1 + int.from_bytes(data[24:27], "little")
            height = 1 + int.from_bytes(data[27:30], "little")
        elif data[12:16] == b"VP8L" and data[20] == 0x2F:
            bits = int.from_bytes(data[21:25], "little")
            width, height = (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        else:
            raise ValidationError("Use WebP estendido ou sem perdas, ou PNG.")
        mime = "image/webp"
    else:
        raise ValidationError("Use uma imagem PNG ou WebP válida. SVG não é aceito.")
    if not (1 <= width <= 2000 and 1 <= height <= 2000):
        raise ValidationError("A logomarca deve ter dimensões entre 1 e 2000 pixels.")
    return data, mime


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
