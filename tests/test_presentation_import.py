from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from unittest.mock import patch
from django.urls import reverse

from apps.presentations.importer import parse_import
from apps.presentations.models import Presentation, ImportReceipt
from apps.billing.models import Feature, TenantFeatureGrant
from apps.tenants.models import Membership, Tenant


QUIZ = """MIVOTE-IMPORT-V1
MODE: QUIZ
TITLE: Redes
DESCRIPTION: Fundamentos
---QUESTION---
TEXT: Qual protocolo?
CHOICE: IP
CHOICE: USB
CORRECT: 1
---END---
---QUESTION---
TEXT: Qual dispositivo?
CHOICE: Roteador
CHOICE: Monitor
---END---
"""
SURVEY = QUIZ.replace("MODE: QUIZ", "MODE: SURVEY").replace("CORRECT: 1\n", "")


class ParserTests(TestCase):
    def test_quiz_survey_and_blank_lines(self):
        quiz = parse_import(QUIZ.replace("---QUESTION---", "\n---QUESTION---\n"))
        self.assertEqual(quiz.pending_count, 1)
        self.assertEqual(quiz.questions[0].correct, 1)
        self.assertEqual(parse_import(SURVEY).mode, "SURVEY")
        self.assertEqual(parse_import("\ufeff" + SURVEY.replace("\n", "\r\n")).mode, "SURVEY")

    def test_friendly_invalid_inputs(self):
        cases = [
            (QUIZ.replace("MIVOTE-IMPORT-V1", "WRONG"), "primeira linha"),
            (QUIZ.replace("MODE: QUIZ\n", ""), "MODE"),
            (QUIZ.replace("TEXT: Qual protocolo?\n", ""), "TEXT"),
            (QUIZ.replace("CHOICE: USB\n", ""), "2 a 6"),
            (QUIZ.replace("CORRECT: 1", "CORRECT: 9"), "CORRECT"),
            (QUIZ.replace("MODE: QUIZ", "MODE: SURVEY"), "não aceita CORRECT"),
            (QUIZ.replace("---END---", "", 1), "feche"),
        ]
        for source, message in cases:
            with self.subTest(message=message), self.assertRaisesMessage(ValidationError, message):
                parse_import(source)


class ImportFlowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user("owner-import@example.test", "pass")
        self.other = user_model.objects.create_user("other-import@example.test", "pass")
        self.tenant = Tenant.objects.create(name="Importações", slug="importacoes")
        self.foreign = Tenant.objects.create(name="Outro", slug="outro-import")
        self.member = Membership.objects.create(tenant=self.tenant, user=self.owner, role=Membership.Role.OWNER)
        self.feature = Feature.objects.create(code="bulk_question_import", name="MiVote Express")
        self.grant = TenantFeatureGrant.objects.create(tenant=self.tenant, feature=self.feature, enabled=True, limit=100)
        Membership.objects.create(tenant=self.foreign, user=self.other, role=Membership.Role.OWNER)
        self.client.force_login(self.owner)
        session = self.client.session
        session["active_tenant_id"] = str(self.tenant.pk)
        session.save()

    def preview(self, source, url=None):
        return self.client.post(url or reverse("presentation_import"), {"source_text": source, "action": "preview"})

    def confirm(self, response, source, url=None):
        return self.client.post(url or reverse("presentation_import"), {
            "source_text": source, "action": "confirm", "preview_token": response.context["preview_token"],
            **({"confirm_existing": "yes"} if url else {}),
        })

    def test_quiz_preview_then_confirm_and_ready_blocked(self):
        response = self.preview(QUIZ)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "1 pendente")
        self.assertEqual(Presentation.objects.count(), 0)
        self.assertEqual(self.confirm(response, QUIZ).status_code, 302)
        row = Presentation.objects.get()
        self.assertEqual(row.kind, Presentation.Kind.QUIZ)
        self.assertEqual(row.status, Presentation.Status.DRAFT)
        self.assertEqual(row.questions.count(), 2)
        self.assertTrue(row.questions.first().choices.get(order=0).is_correct)
        self.assertFalse(row.questions.last().choices.filter(is_correct=True).exists())
        self.client.post(reverse("presentation_ready", args=[row.pk]))
        row.refresh_from_db()
        self.assertEqual(row.status, Presentation.Status.DRAFT)

    def test_file_txt_md_and_survey(self):
        for extension in ("txt", "md"):
            with self.subTest(extension=extension):
                response = self.client.post(reverse("presentation_import"), {
                    "source_file": SimpleUploadedFile(f"questions.{extension}", SURVEY.encode()), "action": "preview",
                })
                self.assertEqual(response.status_code, 200)
                self.assertIsNotNone(response.context["preview"])
                self.assertEqual(response.context["form"].cleaned_data["source"], SURVEY)
                confirmed = self.confirm(response, SURVEY)
                self.assertEqual(confirmed.status_code, 302, str(confirmed.context["form"].errors) if confirmed.context else "")
                self.assertIn("/presentations/", confirmed["Location"])
                self.assertEqual(Presentation.objects.filter(kind=Presentation.Kind.OPINION).count(),
                                 1 if extension == "txt" else 2)
        self.assertEqual(Presentation.objects.filter(kind=Presentation.Kind.OPINION).count(), 2)

    def test_existing_append_and_mode_guard(self):
        first = self.preview(QUIZ)
        self.confirm(first, QUIZ)
        row = Presentation.objects.get()
        url = reverse("presentation_import_existing", args=[row.pk])
        self.assertEqual(self.preview(SURVEY, url).context["preview"], None)
        rejected = self.preview(QUIZ, url)
        self.assertEqual(self.client.post(url, {"source_text": QUIZ, "action": "confirm", "preview_token": rejected.context["preview_token"]}).status_code, 200)
        self.assertEqual(row.questions.count(), 2)
        response = self.preview(QUIZ.replace("TITLE: Redes", "TITLE: Redes II"), url)
        self.confirm(response, QUIZ.replace("TITLE: Redes", "TITLE: Redes II"), url)
        row.refresh_from_db()
        self.assertEqual(row.title, "Redes II")
        self.assertEqual(list(row.questions.values_list("order", flat=True)), [0, 1, 2, 3])

    def test_tampering_and_cross_tenant(self):
        preview = self.preview(QUIZ)
        self.assertEqual(self.confirm(preview, QUIZ.replace("TITLE: Redes", "TITLE: Outro")).status_code, 200)
        self.assertFalse(Presentation.objects.exists())
        self.client.force_login(self.other)
        session = self.client.session
        session["active_tenant_id"] = str(self.foreign.pk)
        session.save()
        self.assertEqual(self.confirm(preview, QUIZ).status_code, 403)
        self.assertFalse(Presentation.objects.exists())
        self.assertEqual(self.client.get(reverse("presentation_import_existing", args=[self.tenant.pk])).status_code, 404)

    def test_suspended_member_and_anonymous(self):
        self.member.is_active = False
        self.member.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(reverse("presentation_import")).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.post(reverse("presentation_import"), {"source_text": QUIZ}).status_code, 302)

    def test_csrf_and_atomic_failure(self):
        protected = Client(enforce_csrf_checks=True)
        protected.force_login(self.owner)
        session = protected.session
        session["active_tenant_id"] = str(self.tenant.pk)
        session.save()
        self.assertEqual(protected.post(reverse("presentation_import"), {"source_text": QUIZ}).status_code, 403)
        preview = self.preview(QUIZ)
        from apps.presentations.models import Choice
        original_save = Choice.save
        calls = [0]
        def fail_second(instance, *args, **kwargs):
            calls[0] += 1
            if calls[0] == 2:
                raise RuntimeError("write failed")
            return original_save(instance, *args, **kwargs)
        with patch.object(Choice, "save", fail_second), self.assertRaises(RuntimeError):
            self.confirm(preview, QUIZ)
        self.assertEqual(Presentation.objects.count(), 0)

    def test_upload_validation(self):
        for name, content in (("questions.csv", SURVEY.encode()), ("questions.txt", b"\xff\xfe")):
            response = self.client.post(reverse("presentation_import"), {
                "source_file": SimpleUploadedFile(name, content), "action": "preview",
            })
            self.assertEqual(response.status_code, 200)
            self.assertIsNone(response.context["preview"])
        self.assertEqual(Presentation.objects.count(), 0)

    def test_feature_gate_and_plan_limit(self):
        self.grant.enabled = False
        self.grant.save(update_fields=["enabled"])
        self.assertEqual(self.client.get(reverse("presentation_import")).status_code, 403)
        self.assertEqual(self.preview(QUIZ).status_code, 403)
        self.assertNotContains(self.client.get(reverse("presentation_create")), "MiVote Express")
        self.grant.enabled = True
        self.grant.limit = 1
        self.grant.save(update_fields=["enabled", "limit"])
        response = self.preview(QUIZ)
        self.assertIsNone(response.context["preview"])
        self.assertContains(response, "limite deste workspace")

    def test_batch_review_and_duplicate_confirm(self):
        preview = self.preview(QUIZ)
        data = {"source_text": QUIZ, "action": "confirm", "preview_token": preview.context["preview_token"],
                "review_title": "Redes revisadas", "review_text_1": "Pergunta revisada?",
                "review_choice_1_1": "Internet Protocol", "review_correct_2": "2"}
        first = self.client.post(reverse("presentation_import"), data)
        self.assertEqual(first.status_code, 302)
        second = self.client.post(reverse("presentation_import"), data)
        self.assertEqual(second.status_code, 302)
        self.assertEqual(Presentation.objects.count(), 1)
        self.assertEqual(ImportReceipt.objects.count(), 1)
        row = Presentation.objects.get()
        self.assertEqual(row.title, "Redes revisadas")
        self.assertEqual(row.questions.first().text, "Pergunta revisada?")
        self.assertTrue(row.questions.last().choices.get(order=1).is_correct)

    def test_invalid_batch_review_and_xss_escaped(self):
        preview = self.preview(QUIZ)
        data = {"source_text": QUIZ, "action": "confirm", "preview_token": preview.context["preview_token"],
                "review_correct_1": "9"}
        response = self.client.post(reverse("presentation_import"), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pergunta 1")
        self.assertFalse(Presentation.objects.exists())
        malicious = QUIZ.replace("TITLE: Redes", "TITLE: <script>alert(1)</script>")
        response = self.preview(malicious)
        self.assertNotContains(response, "<script>alert(1)</script>", html=False)
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;", html=False)


class ExpressEntitlementTests(TestCase):
    def test_premium_plan_only_and_tenant_override(self):
        from django.core.management import call_command
        from apps.billing.entitlements import feature_limit
        from apps.billing.models import Plan, PlanFeature
        from io import StringIO

        call_command("init_plans", stdout=StringIO())
        free = Plan.objects.get(code="free")
        premium = Plan.objects.get(code="premium")
        tenant = Tenant.objects.create(name="Free", slug="free-import", plan=free)
        self.assertEqual(feature_limit(tenant, "bulk_question_import"), (False, None))
        tenant.plan = premium
        tenant.save(update_fields=["plan"])
        self.assertEqual(feature_limit(tenant, "bulk_question_import"), (True, 100))
        feature = Feature.objects.get(code="bulk_question_import")
        TenantFeatureGrant.objects.create(tenant=tenant, feature=feature, enabled=False)
        self.assertEqual(feature_limit(tenant, "bulk_question_import"), (False, None))
        self.assertFalse(PlanFeature.objects.filter(plan=free, feature=feature, enabled=True).exists())

    def test_demo_grant_command_rejects_test_settings(self):
        from django.core.management import call_command
        from django.core.management.base import CommandError
        with self.assertRaisesMessage(CommandError, "somente"):
            call_command("enable_demo_express", "00000000-0000-0000-0000-000000000000")
