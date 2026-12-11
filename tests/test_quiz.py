from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse

from apps.live_sessions.models import LiveSession, Participant, Response
from apps.live_sessions.services import create_session, process_deadline, ranking, podium, record_response, transition
from apps.presentations.models import Choice, Presentation, Question
from apps.tenants.models import Membership, Tenant


class QuizJourneyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user("quiz-owner@example.test", "pass-example")
        self.tenant = Tenant.objects.create(name="Quiz", slug="quiz-journey")
        Membership.objects.create(user=self.user, tenant=self.tenant, role=Membership.Role.OWNER)
        self.presentation = Presentation.objects.create(
            tenant=self.tenant, author=self.user, title="Dez perguntas", kind=Presentation.Kind.QUIZ,
            status=Presentation.Status.READY,
        )
        for index in range(10):
            question = Question.objects.create(presentation=self.presentation, text=f"Pergunta {index + 1}", order=index)
            Choice.objects.create(question=question, text="Resposta correta", order=0, is_correct=True)
            Choice.objects.create(question=question, text="Outra resposta", order=1)
        self.owner = Client()
        self.owner.force_login(self.user)
        session = self.owner.session
        session["active_tenant_id"] = str(self.tenant.pk)
        session.save()

    def clients(self, live):
        browsers = []
        for name in ("Ana", "Beto", "Caio"):
            browser = Client()
            self.assertEqual(browser.post(reverse("live_join", args=[live.pin]), {"pin": live.pin, "nickname": name}).status_code, 302)
            browser.get(reverse("live_room", args=[live.pin]))
            browsers.append(browser)
        self.assertEqual(Participant.objects.filter(session=live).count(), 3)
        return browsers

    def test_ten_questions_three_clients_complete_and_rank(self):
        live = create_session(self.presentation, self.user)
        self.assertEqual(live.timeout_seconds, 20)
        self.assertEqual(self.owner.get(reverse("live_control", args=[live.pk])).status_code, 200)
        self.assertEqual(self.owner.get(reverse("live_stage", args=[live.pk])).status_code, 200)
        browsers = self.clients(live)
        self.assertEqual(self.owner.post(reverse("live_action", args=[live.pk, "release"])).status_code, 302)
        live.refresh_from_db()
        self.assertIsNotNone(live.lobby_deadline)
        self.assertTrue(process_deadline(live.pk, now=live.lobby_deadline + timedelta(milliseconds=1)))
        for index in range(10):
            live.refresh_from_db()
            self.assertEqual(live.state, LiveSession.State.OPEN)
            self.assertEqual(live.current_question.order, index)
            self.assertEqual(live.current_question.eligibilities.count(), 3)
            self.assertEqual(self.owner.get(reverse("live_control", args=[live.pk])).status_code, 200)
            correct = live.current_question.choices.get(is_correct=True)
            room = browsers[0].get(reverse("live_room", args=[live.pin])).content.decode()
            self.assertIn("Pergunta", room)
            self.assertNotIn("✓ Correta", room)
            self.assertNotIn("is_correct", room)
            for browser in browsers:
                with patch("apps.live_sessions.services.timezone.now", return_value=live.current_question.opened_at + timedelta(seconds=3)):
                    self.assertEqual(browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(correct.pk)}).status_code, 302)
            live.refresh_from_db()
            self.assertEqual(live.state, LiveSession.State.OPEN)
            self.assertEqual(live.question_deadline, live.current_question.opened_at + timedelta(seconds=20))
            clock = browsers[0].get(reverse("live_participant_status", args=[live.pin])).json()
            self.assertEqual(clock["deadline"], live.question_deadline.isoformat())
            self.assertIn("server_now", clock)
            self.assertFalse(process_deadline(live.pk, now=live.question_deadline - timedelta(milliseconds=1)))
            self.assertEqual(Response.objects.filter(session=live, question=live.current_question).count(), 3)
            self.assertTrue(process_deadline(live.pk, now=live.question_deadline + timedelta(milliseconds=1)))
            live.refresh_from_db()
            self.assertEqual(live.state, LiveSession.State.CORRECTION)
            self.assertEqual(Response.objects.filter(session=live, question=live.current_question).count(), 3)
            self.assertEqual(self.owner.get(reverse("live_presenter_status", args=[live.pk])).json()["response_total"], (index + 1) * 3)
            self.assertContains(browsers[0].get(reverse("live_room", args=[live.pin])), "Resposta correta")
            self.assertTrue(process_deadline(live.pk, now=live.question_deadline + timedelta(milliseconds=1)))
            live.refresh_from_db()
            self.assertEqual(live.state, LiveSession.State.PODIUM)
            self.assertTrue(process_deadline(live.pk, now=live.question_deadline + timedelta(milliseconds=1)))
        live.refresh_from_db()
        self.assertEqual(live.state, LiveSession.State.FINISHED)
        self.assertEqual(Response.objects.filter(session=live).count(), 30)
        self.assertEqual([item.points_total for item in ranking(live)], [10000] * 3)
        self.assertEqual([item.rank for item in ranking(live)], [1, 1, 1])
        self.assertEqual(self.owner.get(reverse("live_quiz_report", args=[live.pk])).status_code, 200)
        self.assertContains(self.owner.get(reverse("presentation_quiz_report", args=[self.presentation.pk])), "30")
        self.assertContains(browsers[0].get(reverse("live_room", args=[live.pin])), "Seu resultado")

    def test_deadline_pause_late_vote_and_snapshot(self):
        live = create_session(self.presentation, self.user)
        browsers = self.clients(live)
        transition(live.pk, "start")
        live.refresh_from_db()
        original = live.current_question.choices.get(is_correct=True)
        Choice.objects.filter(pk=original.source_choice_id).update(text="Alterada", is_correct=False)
        self.assertEqual(live.current_question.choices.get(is_correct=True).text, "Resposta correta")
        late = Client()
        late.post(reverse("live_join", args=[live.pin]), {"pin": live.pin, "nickname": "Tardio"})
        self.assertContains(late.get(reverse("live_room", args=[live.pin])), "Aguarde a próxima pergunta")
        transition(live.pk, "pause")
        self.assertContains(browsers[0].get(reverse("live_room", args=[live.pin])), "Quiz pausado")
        with self.assertRaises(ValidationError):
            record_response(live.pk, Participant.objects.get(nickname="Ana", session=live).pk, original.pk)
        live.refresh_from_db()
        self.assertFalse(process_deadline(live.pk, now=live.question_deadline + timedelta(seconds=30)))
        transition(live.pk, "resume")
        live.refresh_from_db()
        with patch("apps.live_sessions.services.timezone.now", return_value=live.question_deadline + timedelta(seconds=1)):
            with self.assertRaises(ValidationError):
                record_response(live.pk, Participant.objects.get(nickname="Ana", session=live).pk, original.pk)
        self.assertEqual(Response.objects.filter(session=live).count(), 0)
        self.assertTrue(process_deadline(live.pk, now=live.question_deadline + timedelta(seconds=1)))
        self.assertFalse(process_deadline(live.pk, now=live.question_deadline + timedelta(seconds=1)))

    def test_manual_close_can_override_full_question_time(self):
        live = create_session(self.presentation, self.user)
        self.clients(live)
        transition(live.pk, "start")
        live.refresh_from_db()
        self.assertEqual(live.state, LiveSession.State.OPEN)
        self.assertTrue(live.question_deadline > live.current_question.opened_at)
        self.assertEqual(self.owner.post(reverse("live_action", args=[live.pk, "close"])).status_code, 302)
        live.refresh_from_db()
        self.assertEqual(live.state, LiveSession.State.CORRECTION)

    def test_quiz_requires_correct_choice_and_cross_tenant_report_denied(self):
        Choice.objects.filter(question=self.presentation.questions.first(), is_correct=True).update(is_correct=False)
        with self.assertRaises(ValidationError):
            create_session(self.presentation, self.user)
        self.assertEqual(LiveSession.objects.count(), 0)

    def test_no_participants_waits_and_report_is_private(self):
        live = create_session(self.presentation, self.user)
        transition(live.pk, "release")
        live.refresh_from_db()
        self.assertTrue(process_deadline(live.pk, now=live.lobby_deadline + timedelta(seconds=1)))
        live.refresh_from_db()
        self.assertEqual(live.state, LiveSession.State.LOBBY)
        self.assertIsNone(live.lobby_deadline)
        self.assertTrue(live.lobby_waiting_for_participants)
        self.assertFalse(process_deadline(live.pk, now=live.created_at + timedelta(hours=1)))
        self.assertEqual(Client().get(reverse("live_quiz_report", args=[live.pk])).status_code, 302)
        outsider = get_user_model().objects.create_user("outsider-quiz@example.test", "pass-example")
        outsider_tenant = Tenant.objects.create(name="Outro", slug="other-quiz")
        Membership.objects.create(user=outsider, tenant=outsider_tenant, role=Membership.Role.OWNER)
        client = Client()
        client.force_login(outsider)
        self.assertEqual(client.get(reverse("live_control", args=[live.pk])).status_code, 404)
        self.assertEqual(client.get(reverse("presentation_quiz_report", args=[self.presentation.pk])).status_code, 404)

    def test_score_speed_and_real_ties(self):
        live = create_session(self.presentation, self.user)
        browsers = self.clients(live)
        transition(live.pk, "start")
        live.refresh_from_db()
        correct = live.current_question.choices.get(is_correct=True)
        wrong = live.current_question.choices.get(is_correct=False)
        for browser, choice in zip(browsers, (correct, correct, wrong)):
            browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(choice.pk)})
        self.assertEqual(Response.objects.filter(session=live, points=1000).count(), 2)
        self.assertEqual(Response.objects.filter(session=live, points=0).count(), 1)
        Response.objects.filter(session=live, points=1000).update(elapsed_ms=1000)
        self.assertEqual([item.rank for item in podium(live)], [1, 1])
        self.assertEqual([item.rank for item in ranking(live)], [1, 1, 3])

    def test_kind_is_frozen_and_correct_answer_not_public_before_close(self):
        live = create_session(self.presentation, self.user)
        browsers = self.clients(live)
        transition(live.pk, "start")
        self.presentation.kind = Presentation.Kind.OPINION
        self.presentation.save(update_fields=["kind"])
        live.refresh_from_db()
        self.assertEqual(live.kind, Presentation.Kind.QUIZ)
        public_room = browsers[0].get(reverse("live_room", args=[live.pin])).content.decode()
        self.assertNotIn("✓ Correta", public_room)
        self.assertNotIn("is_correct", public_room)
        self.assertNotIn("is_correct", self.owner.get(reverse("live_presenter_status", args=[live.pk])).content.decode())
        self.assertNotIn("✓ Correta", self.owner.get(reverse("live_stage", args=[live.pk])).content.decode())
        transition(live.pk, "finish")
        self.assertEqual(self.owner.get(reverse("live_quiz_report", args=[live.pk])).status_code, 200)
        self.assertEqual(self.owner.get(reverse("presentation_quiz_report", args=[self.presentation.pk])).status_code, 200)
