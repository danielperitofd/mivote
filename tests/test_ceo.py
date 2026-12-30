from datetime import timedelta
from decimal import Decimal
import struct
import zlib

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.billing.ceo import public_social_proofs
from apps.billing.models import (BillingCustomer, BillingInvoice, BillingSubscription, CommercialAudit,
                                 Feature, Plan, PlanFeature, PlanPrice, SocialProof,
                                 StripePriceReference, TenantFeatureGrant)
from apps.tenants.models import Tenant, Membership
from apps.presentations.models import Presentation


def tiny_png():
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00")) + chunk(b"IEND", b""))


class CEOSecurityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ceo = get_user_model().objects.create_superuser("ceo@example.invalid", "password")
        cls.regular = get_user_model().objects.create_user("user@example.invalid", "password")
        cls.staff = get_user_model().objects.create_user("staff@example.invalid", "password", is_staff=True)
        cls.tenant = Tenant.objects.create(name="Workspace", slug="workspace-ceo")
        Membership.objects.create(user=cls.regular, tenant=cls.tenant, role=Membership.Role.OWNER)
        cls.plan = Plan.objects.create(code="free", name="Free", is_active=True)
        cls.price = PlanPrice.objects.create(plan=cls.plan, currency="BRL", period="month", amount=Decimal("0.00"))
        cls.feature = Feature.objects.create(code="bulk_question_import", name="MiVote Express", is_implemented=True)

    def test_access_requires_active_staff_superuser_on_every_private_page(self):
        routes = [reverse("ceo_placeholder"), reverse("ceo_users"), reverse("ceo_clients"), reverse("ceo_client_detail", args=[self.tenant.pk]),
                  reverse("ceo_catalog"), reverse("ceo_plan_detail", args=[self.plan.pk]), reverse("ceo_finance"),
                  reverse("ceo_operations"), reverse("ceo_audit"), reverse("ceo_social")]
        for url in routes:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)
                for user in (self.regular, self.staff):
                    self.client.force_login(user)
                    self.assertEqual(self.client.get(url).status_code, 403)
                self.client.force_login(self.ceo)
                self.assertEqual(self.client.get(url).status_code, 200)
                self.client.logout()

    def test_mutations_require_post_and_csrf(self):
        url = reverse("ceo_client_change", args=[self.tenant.pk])
        self.client.force_login(self.ceo)
        self.assertEqual(self.client.get(url).status_code, 405)
        protected = Client(enforce_csrf_checks=True)
        protected.force_login(self.ceo)
        self.assertEqual(protected.post(url, {"action": "state", "justification": "Teste controlado", "confirm": "yes"}).status_code, 403)

    @override_settings(MIVOTE_STRIPE_ENABLED=False)
    def test_finance_filters_paid_receipts_and_labels_disabled_integration(self):
        paid_price = PlanPrice.objects.create(plan=self.plan, currency="USD", period="month", amount=Decimal("10.00"))
        reference = StripePriceReference.objects.create(local_price=paid_price, environment="test",
            product_id="prod_test", price_id="price_test", currency="USD", period="month", amount=Decimal("10.00"))
        customer = BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        subscription = BillingSubscription.objects.create(tenant=self.tenant, customer=customer,
            price_reference=reference, external_id="sub_test", status="active",
            paid_through=timezone.now() + timedelta(days=30))
        BillingInvoice.objects.create(subscription=subscription, external_id="in_old", currency="USD",
            amount_paid_minor=1000, status="paid", paid_at=timezone.now() - timedelta(days=45))
        BillingInvoice.objects.create(subscription=subscription, external_id="in_now", currency="USD",
            amount_paid_minor=2000, status="paid", paid_at=timezone.now())
        self.client.force_login(self.ceo)
        response = self.client.get(reverse("ceo_finance"), {"period": "7"})
        self.assertContains(response, "Integração financeira indisponível")
        self.assertContains(response, "Sandbox · dados de teste")
        self.assertEqual(response.context["financial"]["test"]["USD"]["received"], Decimal("20.00"))
        self.assertEqual(response.context["financial"]["test"]["USD"]["active"], 1)
        self.assertEqual(response.context["financial"]["live"]["BRL"]["received"], Decimal("0.00"))
        self.assertContains(response, "Sem contratos ou faturas neste ambiente e moeda")

    def test_paid_plan_does_not_grant_ceo_access(self):
        for code in ("premium", "enterprise"):
            with self.subTest(code=code):
                self.tenant.plan = Plan.objects.create(code=code, name=code.title())
                self.tenant.save(update_fields=["plan"])
                self.client.force_login(self.regular)
                self.assertEqual(self.client.get(reverse("ceo_placeholder")).status_code, 403)
                self.assertEqual(self.client.post(reverse("ceo_grant_change", args=[self.tenant.pk, self.feature.pk]),
                                                  {"enabled": "on", "justification": "Tentativa indevida", "confirm": "yes"}).status_code, 403)
        self.assertFalse(TenantFeatureGrant.objects.exists())

    def test_plan_change_preserves_content_and_audits(self):
        other = Plan.objects.create(code="premium", name="Premium", is_active=True)
        Presentation.objects.create(tenant=self.tenant, author=self.regular, title="Conteúdo preservado")
        self.client.force_login(self.ceo)
        response = self.client.post(reverse("ceo_client_change", args=[self.tenant.pk]), {
            "action": "plan", "plan": other.pk, "justification": "Mudança autorizada", "confirm": "yes"})
        self.assertEqual(response.status_code, 302)
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.plan_id, other.pk)
        self.assertEqual(Presentation.objects.filter(tenant=self.tenant).count(), 1)
        self.assertTrue(CommercialAudit.objects.filter(operation="tenant_change", justification="Mudança autorizada").exists())

    def test_decimal_price_and_invalid_value(self):
        self.client.force_login(self.ceo)
        self.assertContains(self.client.get(reverse("ceo_plan_detail", args=[self.plan.pk])), 'value="0.00"')
        url = reverse("ceo_catalog_change", args=["price", self.price.pk])
        self.client.post(url, {"amount": "29.90", "is_active": "on", "justification": "Preço aprovado", "confirm": "yes"})
        self.price.refresh_from_db()
        self.assertEqual(self.price.amount, Decimal("29.90"))
        self.client.post(url, {"amount": "-1", "is_active": "on", "justification": "Preço inválido", "confirm": "yes"})
        self.price.refresh_from_db()
        self.assertEqual(self.price.amount, Decimal("29.90"))

    def test_premium_grant_and_revocation(self):
        self.client.force_login(self.ceo)
        url = reverse("ceo_grant_change", args=[self.tenant.pk, self.feature.pk])
        self.client.post(url, {"enabled": "on", "justification": "Express autorizado", "confirm": "yes"})
        self.assertTrue(TenantFeatureGrant.objects.get(tenant=self.tenant, feature=self.feature).enabled)
        self.client.post(url, {"justification": "Express revogado", "confirm": "yes"})
        self.assertFalse(TenantFeatureGrant.objects.get(tenant=self.tenant, feature=self.feature).enabled)
        self.assertEqual(CommercialAudit.objects.filter(operation="grant_change").count(), 2)

    def test_associate_feature_and_preserve_stable_code(self):
        self.client.force_login(self.ceo)
        response = self.client.post(reverse("ceo_catalog_add_feature", args=[self.plan.pk]), {
            "feature": self.feature.pk, "enabled": "on", "justification": "Associação autorizada", "confirm": "yes"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(PlanFeature.objects.filter(plan=self.plan, feature=self.feature, enabled=True).exists())
        self.assertTrue(CommercialAudit.objects.filter(operation="feature_association").exists())
        self.client.post(reverse("ceo_catalog_change", args=["plan", self.plan.pk]), {
            "name": "Free", "description": "Descrição nova", "display_order": 0, "is_active": "on",
            "code": "changed", "justification": "Descrição autorizada", "confirm": "yes"})
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.code, "free")

    def test_social_proof_requires_authorization_and_revokes_immediately(self):
        self.client.force_login(self.ceo)
        response = self.client.post(reverse("ceo_social_create"), {
            "tenant": str(self.tenant.pk), "public_name": "Instituição autorizada", "category": "Educação",
            "authorization_reference": "Documento interno de autorização", "justification": "Cadastro autorizado",
            "confirm": "yes", "logo": SimpleUploadedFile("logo.png", tiny_png(), content_type="image/png")})
        self.assertEqual(response.status_code, 302, response.context["form"].errors if response.context else "")
        proof = SocialProof.objects.get()
        logo_url = reverse("social_logo", args=[proof.pk])
        self.assertEqual(self.client.get(logo_url).status_code, 404)
        self.assertFalse(public_social_proofs().exists())
        action_url = reverse("ceo_social_change", args=[proof.pk])
        self.client.post(action_url, {"action": "review", "justification": "Revisão concluída", "confirm": "yes"})
        self.client.post(action_url, {"action": "approve", "justification": "Autorização conferida", "confirm": "yes"})
        logo_response = self.client.get(logo_url)
        self.assertEqual(logo_response.status_code, 200)
        self.assertIn("no-store", logo_response["Cache-Control"])
        self.assertIn("no-cache", logo_response["Cache-Control"])
        self.assertTrue(public_social_proofs().exists())
        self.client.post(action_url, {"action": "revoke", "justification": "Autorização revogada", "confirm": "yes"})
        self.assertEqual(self.client.get(logo_url).status_code, 404)
        self.assertFalse(public_social_proofs().exists())

    def test_invalid_upload_never_creates_public_row(self):
        self.client.force_login(self.ceo)
        response = self.client.post(reverse("ceo_social_create"), {
            "tenant": str(self.tenant.pk), "public_name": "Não autorizado", "justification": "Arquivo inválido",
            "authorization_reference": "Documento", "confirm": "yes",
            "logo": SimpleUploadedFile("logo.svg", b"<svg onload='alert(1)'></svg>", content_type="image/svg+xml")})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(SocialProof.objects.exists())

    def test_indicators_are_real_and_finance_has_no_fake_revenue(self):
        self.client.force_login(self.ceo)
        response = self.client.get(reverse("ceo_placeholder"))
        self.assertEqual(response.context["metrics"]["presentations"], 0)
        self.assertContains(self.client.get(reverse("ceo_finance")), "Indisponível")

    def test_existing_admin_catalogue_form_requires_reason(self):
        self.client.force_login(self.ceo)
        response = self.client.get(reverse("admin:billing_plan_change", args=[self.plan.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "audit_justification")
        changed = self.client.post(reverse("admin:billing_plan_change", args=[self.plan.pk]), {
            "name": "Free", "description": "Descrição administrativa", "display_order": "0",
            "is_active": "on", "audit_justification": "Mudança no Admin", "_save": "Salvar"})
        self.assertEqual(changed.status_code, 302)
        self.assertTrue(CommercialAudit.objects.filter(operation="plan_change", justification="Mudança no Admin").exists())
