from decimal import Decimal
from io import BytesIO

from django.test import TestCase, override_settings
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.billing.ceo_forms import validated_logo
from apps.billing.models import Feature, Plan, PlanFeature, PlanPrice, SocialProof
from django.contrib.auth import get_user_model
from apps.tenants.models import Tenant


class PublicLandingTests(TestCase):
    @override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=False)
    def test_closed_signup_keeps_pin_entry_and_no_signup_link(self):
        response = self.client.get(reverse("landing"))
        self.assertContains(response, "Acesso para convidados")
        self.assertContains(response, reverse("join"))
        self.assertNotContains(response, reverse("account_signup"))
        self.assertNotContains(response, "Instituições que autorizaram")

    @override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=True)
    def test_open_signup_links_to_existing_allauth_flow(self):
        self.assertContains(self.client.get(reverse("landing")), reverse("account_signup"))

    def test_only_published_active_catalog_and_authorized_proof_are_public(self):
        free = Plan.objects.create(code="free", name="Free", is_active=True, is_published=True)
        PlanPrice.objects.create(plan=free, currency="BRL", period="month", amount=Decimal("0.00"))
        pro = Plan.objects.create(code="pro", name="Pro", is_active=True, is_published=True)
        PlanPrice.objects.create(plan=pro, currency="BRL", period="month", amount=Decimal("29.90"))
        PlanPrice.objects.create(plan=pro, currency="USD", period="month", amount=Decimal("5.99"))
        feature = Feature.objects.create(code="future-report", name="Relatório futuro", is_implemented=False)
        PlanFeature.objects.create(plan=pro, feature=feature, enabled=True, limit=12)
        Plan.objects.create(code="hidden", name="Oculto", is_active=True, is_published=False)
        tenant = Tenant.objects.create(name="Instituição", slug="institution-landing")
        SocialProof.objects.create(tenant=tenant, public_name="Marca sem autorização", logo_data=b"png",
                                   logo_mime="image/png", is_visible=True)
        response = self.client.get(reverse("landing"))
        self.assertContains(response, "MiVote</span><h3>Free")
        self.assertContains(response, 'data-currency="USD" data-period="month"')
        self.assertContains(response, "5,99")
        self.assertContains(response, "Relatório futuro: 12")
        self.assertContains(response, "Em breve")
        self.assertNotContains(response, "Oculto")
        self.assertNotContains(response, "Marca sem autorização")

    def test_old_approved_logo_remains_private_until_reprocessed(self):
        tenant = Tenant.objects.create(name="Instituição", slug="old-logo-landing")
        approver = get_user_model().objects.create_superuser("approver@example.invalid", "test-password")
        row = SocialProof.objects.create(
            tenant=tenant, public_name="Marca antiga", logo_data=b"old-bytes",
            logo_mime="image/png", is_visible=True, authorized=True,
            status=SocialProof.Status.APPROVED, authorization_reference="Autorização",
            authorized_at=timezone.now(), approved_at=timezone.now(), approved_by=approver,
        )
        self.assertNotContains(self.client.get(reverse("landing")), "Marca antiga")
        self.assertEqual(self.client.get(reverse("social_logo", args=[row.pk])).status_code, 404)

    def test_image_is_decoded_reencoded_and_metadata_removed(self):
        from PIL import Image, PngImagePlugin
        image = Image.new("RGBA", (2, 2), (20, 40, 60, 0))
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Comment", "private-note")
        source = BytesIO()
        image.save(source, format="PNG", pnginfo=metadata)
        data, mime = validated_logo(SimpleUploadedFile("logo.png", source.getvalue()))
        self.assertEqual(mime, "image/png")
        self.assertNotIn(b"private-note", data)
        with Image.open(BytesIO(data)) as decoded:
            self.assertEqual(decoded.mode, "RGBA")
            self.assertEqual(decoded.getpixel((0, 0))[3], 0)
        with self.assertRaises(ValidationError):
            validated_logo(SimpleUploadedFile("broken.png", source.getvalue()[:-7]))
        with self.assertRaises(ValidationError):
            validated_logo(SimpleUploadedFile("logo.svg", b"<svg></svg>"))
        oversized = BytesIO()
        Image.new("RGB", (2001, 1)).save(oversized, format="PNG")
        with self.assertRaises(ValidationError):
            validated_logo(SimpleUploadedFile("wide.png", oversized.getvalue()))
        animation = BytesIO()
        Image.new("RGB", (2, 2), "red").save(
            animation, format="WEBP", save_all=True,
            append_images=[Image.new("RGB", (2, 2), "blue")], duration=100,
        )
        with self.assertRaises(ValidationError):
            validated_logo(SimpleUploadedFile("animated.webp", animation.getvalue()))

    def test_demo_is_local_and_public_routes_are_not_indexed_by_default(self):
        from apps.presentations.models import Presentation
        from apps.live_sessions.models import LiveSession, Response
        before = (Presentation.objects.count(), LiveSession.objects.count(), Response.objects.count())
        response = self.client.get(reverse("landing"))
        self.assertContains(response, "data-try-mivote")
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")
        self.assertEqual(before, (Presentation.objects.count(), LiveSession.objects.count(), Response.objects.count()))

    @override_settings(MIVOTE_PUBLIC_INDEXING_ENABLED=True, DEBUG=False)
    def test_indexing_opt_in_never_includes_private_routes(self):
        self.assertNotIn("X-Robots-Tag", self.client.get(reverse("landing")))
        self.assertNotIn("X-Robots-Tag", self.client.get(reverse("pricing")))
        self.assertEqual(self.client.get(reverse("workspace"))["X-Robots-Tag"], "noindex, nofollow")
