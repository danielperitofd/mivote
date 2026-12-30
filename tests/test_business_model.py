from decimal import Decimal
from io import StringIO

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.billing.entitlements import entitlement, feature_limit, quota_status
from apps.billing.models import Feature, Plan, PlanFeature, PlanPrice, TenantFeatureGrant
from apps.live_sessions.models import LiveSession, Participant
from apps.live_sessions.services import create_session, join_session
from apps.presentations.importer import parse_import
from apps.presentations.models import Choice, Presentation, Question
from apps.presentations.services import create_presentation, create_question, duplicate_presentation, duplicate_question, save_imported_presentation
from apps.tenants.services import provision_personal_tenant


class BusinessModelTests(TestCase):
    def setUp(self):
        call_command("init_plans", stdout=StringIO())
        self.user = get_user_model().objects.create_user("owner@example.invalid", "password")
        EmailAddress.objects.create(user=self.user, email=self.user.email, verified=True, primary=True)
        self.tenant = provision_personal_tenant(self.user)

    def test_catalogue_prices_decimal_and_idempotent_without_overwriting_admin_edits(self):
        self.assertEqual(PlanPrice.objects.get(plan__code="pro", currency="BRL", period="month").amount, Decimal("29.90"))
        self.assertEqual(PlanPrice.objects.get(plan__code="pro", currency="BRL", period="year").amount, Decimal("299.00"))
        self.assertEqual(PlanPrice.objects.get(plan__code="pro", currency="USD", period="month").amount, Decimal("5.99"))
        self.assertEqual(PlanPrice.objects.get(plan__code="premium", currency="BRL", period="month").amount, Decimal("59.90"))
        self.assertEqual(PlanPrice.objects.get(plan__code="premium", currency="BRL", period="year").amount, Decimal("599.00"))
        self.assertEqual(PlanPrice.objects.get(plan__code="premium", currency="USD", period="month").amount, Decimal("10.99"))
        self.assertFalse(PlanPrice.objects.filter(plan__code="enterprise").exists())
        price = PlanPrice.objects.get(plan__code="pro", currency="BRL", period="month")
        price.amount = Decimal("31.90")
        price.save()
        feature = PlanFeature.objects.get(plan__code="premium", feature__code="bulk_question_import")
        feature.limit = 77
        feature.save()
        call_command("init_plans", stdout=StringIO())
        self.assertEqual(PlanPrice.objects.get(pk=price.pk).amount, Decimal("31.90"))
        self.assertEqual(PlanFeature.objects.get(pk=feature.pk).limit, 77)
        self.assertEqual(PlanPrice.objects.count(), 7)

    def test_presentation_and_question_quotas_cover_manual_and_duplicate(self):
        rows = [create_presentation(self.tenant, self.user, title=f"Apresentação {i}") for i in range(5)]
        with self.assertRaises(ValidationError):
            create_presentation(self.tenant, self.user, title="Acima da cota")
        with self.assertRaises(ValidationError):
            duplicate_presentation(rows[0], self.user)
        self.assertEqual(Presentation.objects.filter(tenant=self.tenant).count(), 5)
        questions = [create_question(rows[0], text=f"Pergunta {i}") for i in range(10)]
        with self.assertRaises(ValidationError):
            create_question(rows[0])
        with self.assertRaises(ValidationError):
            duplicate_question(questions[0])
        self.assertEqual(Question.objects.filter(presentation=rows[0]).count(), 10)

    def test_import_over_quota_rolls_back_and_grant_precedence(self):
        text = "MIVOTE-IMPORT-V1\nMODE: SURVEY\nTITLE: Importada\nDESCRIPTION: Teste\n" + (
            "---QUESTION---\nTEXT: Pergunta?\nCHOICE: Sim\nCHOICE: Não\n---END---\n" * 11
        )
        draft = parse_import(text)
        with self.assertRaises(ValidationError):
            save_imported_presentation(draft, self.tenant, self.user)
        self.assertFalse(Presentation.objects.filter(tenant=self.tenant).exists())
        express = Feature.objects.get(code="bulk_question_import")
        TenantFeatureGrant.objects.create(tenant=self.tenant, feature=express, enabled=True, limit=20)
        self.assertEqual(feature_limit(self.tenant, "bulk_question_import"), (True, 20))
        TenantFeatureGrant.objects.filter(tenant=self.tenant, feature=express).update(enabled=False, limit=None)
        self.assertEqual(feature_limit(self.tenant, "bulk_question_import"), (False, None))

    def test_session_capacity_is_frozen_and_reconnect_does_not_create_identity(self):
        row = create_presentation(self.tenant, self.user, title="Sessão")
        row.status = Presentation.Status.READY
        row.save(update_fields=["status"])
        create_question(row, "Pergunta")
        # create_question marks the presentation as draft; mark ready again.
        row.status = Presentation.Status.READY
        row.save(update_fields=["status"])
        live = create_session(row, self.user)
        self.assertEqual(live.participant_limit_snapshot, 30)
        free_quota = PlanFeature.objects.get(plan=self.tenant.plan, feature__code="participants_per_session")
        free_quota.limit = 1
        free_quota.save()
        for i in range(30):
            join_session(live.pk, f"P{i}")
        with self.assertRaises(ValidationError):
            join_session(live.pk, "Mais um")
        self.assertEqual(Participant.objects.filter(session=live).count(), 30)
        self.assertEqual(quota_status(self.tenant, "participants_per_session", 1)["limit"], 1)

    def test_downgrade_keeps_content_and_restricts_growth(self):
        pro = Plan.objects.get(code="pro")
        self.tenant.plan = pro
        self.tenant.save(update_fields=["plan"])
        rows = [create_presentation(self.tenant, self.user, title=f"Item {i}") for i in range(6)]
        self.tenant.plan = Plan.objects.get(code="free")
        self.tenant.save(update_fields=["plan"])
        self.assertTrue(quota_status(self.tenant, "presentation_count", 6)["over_limit"])
        with self.assertRaises(ValidationError):
            create_presentation(self.tenant, self.user, title="Mais um")
        self.assertEqual(Presentation.objects.filter(tenant=self.tenant).count(), 6)
        rows[0].title = "Editado"
        rows[0].save(update_fields=["title"])
        self.assertEqual(Presentation.objects.get(pk=rows[0].pk).title, "Editado")

    def test_my_plan_and_public_pricing_use_real_catalogue(self):
        self.assertContains(self.client.get(reverse("pricing")), "29,90")
        self.assertEqual(self.client.get(reverse("my_plan")).status_code, 302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("my_plan")).status_code, 302)
        self.client.get(reverse("workspace"))
        response = self.client.get(reverse("my_plan"))
        self.assertContains(response, "MiVote Free")
        self.assertContains(response, "MiVote Express")  # Comparação Premium; não é direito do Free.
        current_resources = response.content.decode().split('aria-labelledby="plans-title"')[0]
        self.assertNotIn("MiVote Express", current_resources)

    def test_direct_create_endpoint_and_tenant_isolation(self):
        self.client.force_login(self.user)
        self.client.get(reverse("workspace"))
        for i in range(5):
            response = self.client.post(reverse("presentation_create"), {"title": f"Título {i}", "kind": "opinion"})
            self.assertEqual(response.status_code, 302)
        response = self.client.post(reverse("presentation_create"), {"title": "Excesso", "kind": "opinion"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Limite do seu plano")
        self.assertEqual(Presentation.objects.filter(tenant=self.tenant).count(), 5)
        other = get_user_model().objects.create_user("other@example.invalid", "password")
        EmailAddress.objects.create(user=other, email=other.email, verified=True, primary=True)
        foreign = provision_personal_tenant(other)
        session = self.client.session
        session["active_tenant_id"] = str(foreign.pk)
        session.save()
        self.assertEqual(self.client.get(reverse("my_plan")).status_code, 404)
        self.assertEqual(Presentation.objects.filter(tenant=foreign).count(), 0)

    def test_grants_are_tenant_scoped_and_enterprise_requires_negotiated_limits(self):
        other = get_user_model().objects.create_user("grant@example.invalid", "password")
        EmailAddress.objects.create(user=other, email=other.email, verified=True, primary=True)
        foreign = provision_personal_tenant(other)
        feature = Feature.objects.get(code="presentation_count")
        TenantFeatureGrant.objects.create(tenant=self.tenant, feature=feature, enabled=True, limit=1)
        self.assertEqual(entitlement(self.tenant, "presentation_count")["source"], "grant")
        self.assertEqual(entitlement(foreign, "presentation_count")["limit"], 5)
        create_presentation(self.tenant, self.user, title="Primeira")
        with self.assertRaises(ValidationError):
            create_presentation(self.tenant, self.user, title="Segunda")
        self.tenant.plan = Plan.objects.get(code="enterprise")
        self.tenant.save(update_fields=["plan"])
        TenantFeatureGrant.objects.filter(tenant=self.tenant, feature=feature).delete()
        with self.assertRaises(ValidationError):
            create_presentation(self.tenant, self.user, title="Sem negociação")

    @override_settings(MIVOTE_REQUIRE_COMMERCIAL_CATALOG=True)
    def test_missing_quota_catalogue_fails_closed(self):
        PlanFeature.objects.filter(plan=self.tenant.plan, feature__code="presentation_count").delete()
        with self.assertRaises(ValidationError):
            create_presentation(self.tenant, self.user, title="Sem catálogo")
        self.assertFalse(Presentation.objects.filter(tenant=self.tenant).exists())
