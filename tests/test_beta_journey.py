"""Roteiro funcional local; WebSocket e Redis exigem homologação integrada separada."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from apps.live_sessions.models import LiveSession, Response
from apps.live_sessions.services import process_deadline
from apps.presentations.models import Presentation
from apps.tenants.models import Membership, Tenant


class BetaJourneyTests(TestCase):
    def test_presenter_three_participants_results_timer_and_tenant_boundary(self):
        owner = get_user_model().objects.create_user("beta-owner@example.test", "safe-password")
        foreign_user = get_user_model().objects.create_user("beta-foreign@example.test", "safe-password")
        tenant = Tenant.objects.create(name="Beta A", slug="beta-a")
        foreign = Tenant.objects.create(name="Beta B", slug="beta-b")
        Membership.objects.create(user=owner, tenant=tenant, role=Membership.Role.OWNER)
        Membership.objects.create(user=foreign_user, tenant=foreign, role=Membership.Role.OWNER)
        self.assertEqual(self.client.get(reverse("landing")).status_code, 200)
        self.client.force_login(owner)
        session = self.client.session
        session["active_tenant_id"] = str(tenant.pk)
        session.save()
        self.assertEqual(self.client.get(reverse("workspace")).status_code, 200)
        self.assertEqual(self.client.post(reverse("presentation_create"), {"title": "Beta integrada", "description": "Teste"}).status_code, 302)
        presentation = Presentation.objects.get(tenant=tenant, title="Beta integrada")
        for _ in range(2):
            self.assertEqual(self.client.post(reverse("question_create", args=[presentation.pk])).status_code, 302)
        self.assertEqual(self.client.post(reverse("presentation_ready", args=[presentation.pk])).status_code, 302)
        self.assertEqual(self.client.post(reverse("live_create", args=[presentation.pk])).status_code, 302)
        live = LiveSession.objects.get(presentation=presentation)
        self.assertEqual(self.client.post(reverse("live_configure", args=[live.pk]), {
            "advance_mode": "all_answered", "timeout_seconds": "5",
            "publish_results": "automatic", "finish_after_last": "automatic",
        }).status_code, 302)
        participants = []
        for index in range(3):
            browser = Client()
            self.assertEqual(browser.post(reverse("live_join", args=[live.pin]), {"pin": live.pin, "nickname": f"Pessoa {index}"}).status_code, 302)
            self.assertEqual(browser.get(reverse("live_participant_status", args=[live.pin])).status_code, 200)
            participants.append(browser)
        self.assertEqual(self.client.post(reverse("live_action", args=[live.pk, "start"])).status_code, 302)
        for question_number in range(2):
            live.refresh_from_db()
            self.assertEqual(live.current_question.order, question_number)
            self.assertEqual(live.eligibilities.filter(question=live.current_question).count(), 3)
            choice = live.current_question.choices.first()
            for browser in participants:
                browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(choice.pk)})
            live.refresh_from_db()
            self.assertEqual(live.state, LiveSession.State.RESULTS)
            self.assertEqual(Response.objects.filter(session=live, question=live.current_question).count(), 3)
            self.assertTrue(process_deadline(live.pk, now=live.question_deadline + timedelta(seconds=1)))
        live.refresh_from_db()
        self.assertEqual(live.state, LiveSession.State.FINISHED)
        self.assertEqual(Response.objects.filter(session=live).count(), 6)
        self.client.logout()
        self.client.force_login(owner)
        self.assertEqual(self.client.get(reverse("live_control", args=[live.pk])).status_code, 200)
        attacker = Client()
        attacker.force_login(foreign_user)
        self.assertEqual(attacker.get(reverse("live_control", args=[live.pk])).status_code, 404)
