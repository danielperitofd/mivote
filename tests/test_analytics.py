"""Analytics uses isolated session snapshots; no external service or persistent DB."""
from io import BytesIO
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from apps.billing.models import Feature, Plan, TenantFeatureGrant
from apps.live_sessions.analytics import session_analytics
from apps.live_sessions.analytics_exports import _paragraph
from apps.live_sessions.models import (EligibleParticipant, LiveSession, Participant, Response,
                                       SessionChoice, SessionQuestion)
from apps.presentations.models import Presentation
from apps.tenants.models import Membership, Tenant
from reportlab.lib.styles import getSampleStyleSheet


class AnalyticsTests(TestCase):
    def setUp(self):
        cache.clear()
        call_command("init_plans", verbosity=0)
        self.user = get_user_model().objects.create_user("analytics@example.invalid", "fixture-pass")
        self.tenant = Tenant.objects.create(name="Equipe", slug="analytics-team", plan=Plan.objects.get(code="pro"))
        Membership.objects.create(tenant=self.tenant, user=self.user, role=Membership.Role.OWNER)
        self.presentation = Presentation.objects.create(
            tenant=self.tenant, author=self.user, title="Avaliação", kind=Presentation.Kind.QUIZ,
            status=Presentation.Status.READY)
        self.live = LiveSession.objects.create(
            tenant=self.tenant, presentation=self.presentation, presenter=self.user,
            pin="891234", kind=Presentation.Kind.QUIZ, state=LiveSession.State.FINISHED)
        self.q1 = SessionQuestion.objects.create(session=self.live, text="=SOMA(1;1)", order=0)
        self.q2 = SessionQuestion.objects.create(session=self.live, text="Pergunta dois", order=1)
        self.q1_correct = SessionChoice.objects.create(question=self.q1, text="@resposta", order=0, is_correct=True)
        self.q1_wrong = SessionChoice.objects.create(question=self.q1, text="Outra", order=1)
        self.q2_correct = SessionChoice.objects.create(question=self.q2, text="Certa", order=0, is_correct=True)
        SessionChoice.objects.create(question=self.q2, text="Errada", order=1)
        self.ana = Participant.objects.create(session=self.live, nickname="Ana", identity_hash="a" * 64)
        self.beto = Participant.objects.create(session=self.live, nickname="Beto", identity_hash="b" * 64)
        self.anonymous = Participant.objects.create(session=self.live, nickname="", identity_hash="c" * 64)
        for question, people in ((self.q1, (self.ana, self.beto)), (self.q2, (self.ana, self.beto, self.anonymous))):
            for person in people:
                EligibleParticipant.objects.create(session=self.live, question=question, participant=person)
        for question, choice, person, points in (
            (self.q1, self.q1_correct, self.ana, 1000),
            (self.q1, self.q1_wrong, self.beto, 0),
            (self.q2, self.q2_correct, self.ana, 1000),
            (self.q2, self.q2_correct, self.beto, 1000),
        ):
            Response.objects.create(session=self.live, question=question, choice=choice,
                                    participant=person, points=points)
        self.client.force_login(self.user)
        session = self.client.session
        session["active_tenant_id"] = str(self.tenant.pk)
        session.save()

    def test_frozen_denominators_accuracy_difficulty_and_anonymity(self):
        data = session_analytics(self.live)
        self.assertEqual(data["participant_total"], 3)
        self.assertEqual(data["eligible_total"], 3)
        self.assertEqual(data["respondent_total"], 2)
        self.assertEqual(data["participation"], 66.7)
        self.assertEqual(data["response_total"], 4)
        self.assertEqual(data["questions"][0]["participation"], 100.0)
        self.assertEqual(data["questions"][0]["accuracy"], 50.0)
        self.assertEqual(data["questions"][0]["choices"][0]["percent"], 50.0)
        self.assertEqual(data["questions"][1]["participation"], 66.7)
        self.assertEqual(data["questions"][1]["accuracy"], 100.0)
        self.assertEqual(data["difficult"][0]["order"], 1)
        self.assertFalse(data["has_nicknames"])
        self.assertEqual(data["ranking"], [])

    def test_dashboard_filters_and_empty_session(self):
        url = reverse("live_analytics")
        response = self.client.get(url, {"presentation": str(self.presentation.pk), "session": str(self.live.pk)})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "66,7%")
        self.assertContains(response, "50,0%")
        self.assertContains(response, "Ranking individual omitido")
        empty = LiveSession.objects.create(tenant=self.tenant, presentation=self.presentation,
                                           presenter=self.user, pin="891235", kind="quiz", state="finished")
        response = self.client.get(url, {"session": str(empty.pk)})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sem perguntas no snapshot")
        self.assertTrue(self.client.get(reverse("live_analytics_pdf", args=[empty.pk])).content.startswith(b"%PDF-"))
        second = Presentation.objects.create(tenant=self.tenant, author=self.user,
            title="Outra apresentação", kind=Presentation.Kind.OPINION)
        response = self.client.get(url, {"presentation": str(second.pk), "session": str(self.live.pk)})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Nenhuma sessão finalizada para os filtros")
        self.assertEqual(self.client.get(url, {"session": "invalid"}).status_code, 404)
        self.assertEqual(self.client.get(url, {"presentation": "invalid"}).status_code, 404)

    def test_pdf_and_anonymous_xlsx_are_valid_and_bounded(self):
        malicious = '<font color="red">Texto & teste</font>'
        self.assertEqual(_paragraph(malicious, getSampleStyleSheet()["Normal"]).getPlainText(), malicious)
        self.q2.text = malicious
        self.q2.save(update_fields=["text"])
        pdf = self.client.get(reverse("live_analytics_pdf", args=[self.live.pk]))
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF-"))
        self.assertLess(len(pdf.content), 8 * 1024 * 1024)
        self.assertEqual(pdf["Cache-Control"], "no-store")
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        xlsx = self.client.get(reverse("live_analytics_xlsx", args=[self.live.pk]))
        self.assertEqual(xlsx.status_code, 200)
        book = load_workbook(BytesIO(xlsx.content), read_only=True)
        self.assertEqual(book.sheetnames, ["Resumo", "Perguntas", "Distribuição"])
        self.assertEqual(book["Resumo"]["B5"].value, 3)
        self.assertEqual(book["Perguntas"]["B2"].value, "'=SOMA(1;1)")
        self.assertEqual(book["Distribuição"]["C2"].value, "'@resposta")
        self.assertEqual(book["Perguntas"]["B2"].data_type, "s")
        book.close()

    def test_pdf_paginates_long_question_tables(self):
        for order in range(2, 27):
            question = SessionQuestion.objects.create(session=self.live, text=f"Pergunta longa {order}", order=order)
            for choice_order in range(4):
                SessionChoice.objects.create(question=question, text=f"Alternativa {choice_order}", order=choice_order)
        response = self.client.get(reverse("live_analytics_pdf", args=[self.live.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.content.count(b"/Type /Page"), 2)

    def test_identified_quiz_exports_individual_ranking_as_text(self):
        self.anonymous.nickname = "=CMD()"
        self.anonymous.save(update_fields=["nickname"])
        response = self.client.get(reverse("live_analytics_xlsx", args=[self.live.pk]))
        book = load_workbook(BytesIO(response.content), read_only=True)
        self.assertIn("Desempenho individual", book.sheetnames)
        names = [row[1] for row in book["Desempenho individual"].iter_rows(min_row=2, values_only=True)]
        self.assertIn("'=CMD()", names)
        book.close()

    def test_opinion_reports_distribution_without_quiz_or_individual_data(self):
        self.live.kind = Presentation.Kind.OPINION
        self.live.save(update_fields=["kind"])
        data = session_analytics(self.live)
        self.assertFalse(data["quiz"])
        self.assertIsNone(data["questions"][0]["accuracy"])
        self.assertEqual(data["questions"][0]["choices"][0]["count"], 1)
        self.assertEqual(data["ranking"], [])
        response = self.client.get(reverse("live_analytics_xlsx", args=[self.live.pk]))
        book = load_workbook(BytesIO(response.content), read_only=True)
        self.assertNotIn("Desempenho individual", book.sheetnames)
        self.assertEqual(book["Distribuição"]["D2"].value, "Não aplicável")
        book.close()

    def test_free_unimplemented_grant_and_other_tenant_are_denied(self):
        self.tenant.plan = Plan.objects.get(code="free")
        self.tenant.save(update_fields=["plan"])
        self.assertNotContains(self.client.get(reverse("live_list")), "MiVote Analytics")
        self.assertEqual(self.client.get(reverse("live_analytics")).status_code, 403)
        self.assertEqual(self.client.get(reverse("live_analytics_pdf", args=[self.live.pk])).status_code, 403)
        feature = Feature.objects.get(code="advanced_reports")
        TenantFeatureGrant.objects.create(tenant=self.tenant, feature=feature, enabled=True)
        self.assertContains(self.client.get(reverse("live_list")), "MiVote Analytics")
        self.assertEqual(self.client.get(reverse("live_analytics")).status_code, 200)
        self.assertEqual(self.client.get(reverse("live_analytics_xlsx", args=[self.live.pk])).status_code, 403)
        TenantFeatureGrant.objects.create(tenant=self.tenant,
            feature=Feature.objects.get(code="pdf_excel_export"), enabled=True)
        self.assertEqual(self.client.get(reverse("live_analytics_xlsx", args=[self.live.pk])).status_code, 200)
        feature.is_implemented = False
        feature.save(update_fields=["is_implemented"])
        self.assertNotContains(self.client.get(reverse("live_list")), "MiVote Analytics")
        self.assertEqual(self.client.get(reverse("live_analytics")).status_code, 403)
        feature.is_implemented = True
        feature.save(update_fields=["is_implemented"])
        outsider = get_user_model().objects.create_user("other@example.invalid", "fixture-pass")
        other = Tenant.objects.create(name="Outro", slug="analytics-other", plan=Plan.objects.get(code="pro"))
        Membership.objects.create(tenant=other, user=outsider, role=Membership.Role.OWNER)
        client = Client()
        client.force_login(outsider)
        session = client.session
        session["active_tenant_id"] = str(other.pk)
        session.save()
        self.assertEqual(client.get(reverse("live_analytics"), {"session": str(self.live.pk)}).status_code, 404)
        self.assertEqual(client.get(reverse("live_analytics_xlsx", args=[self.live.pk])).status_code, 404)

    def test_only_writer_can_access_and_only_finished_sessions_are_exported(self):
        Membership.objects.filter(tenant=self.tenant, user=self.user).update(role=Membership.Role.ANALYST)
        self.assertEqual(self.client.get(reverse("live_analytics")).status_code, 404)
        self.assertEqual(self.client.get(reverse("live_analytics_pdf", args=[self.live.pk])).status_code, 404)
        Membership.objects.filter(tenant=self.tenant, user=self.user).update(role=Membership.Role.OWNER)
        self.live.state = LiveSession.State.OPEN
        self.live.save(update_fields=["state"])
        self.assertEqual(self.client.get(reverse("live_analytics_pdf", args=[self.live.pk])).status_code, 404)

    def test_export_limit_rejects_large_session(self):
        with patch("apps.live_sessions.analytics.MAX_RESPONSES", 1):
            response = self.client.get(reverse("live_analytics_xlsx", args=[self.live.pk]))
        self.assertEqual(response.status_code, 413)
        self.assertNotIn("attachment", response.headers.get("Content-Disposition", ""))

    def test_download_rate_limit_is_scoped_to_user_and_tenant(self):
        url = reverse("live_analytics_xlsx", args=[self.live.pk])
        for _ in range(6):
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(url).status_code, 429)

    def test_history_window_is_enforced_on_dashboard_and_exports(self):
        LiveSession.objects.filter(pk=self.live.pk).update(created_at=timezone.now() - timedelta(days=181))
        self.live.refresh_from_db()
        self.assertEqual(self.client.get(reverse("live_analytics"), {"session": str(self.live.pk)}).status_code, 404)
        self.assertEqual(self.client.get(reverse("live_analytics_pdf", args=[self.live.pk])).status_code, 404)
