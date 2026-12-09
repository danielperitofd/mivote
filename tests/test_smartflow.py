from datetime import timedelta
import time
from unittest.mock import AsyncMock, patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.live_sessions.models import EligibleParticipant, LiveSession, Response, SessionChoice
from apps.live_sessions.presence import HTTP_TTL, online_count, remove, touch
from apps.live_sessions.services import (
    configure_session, create_session, join_session, process_deadline, record_response, transition,
)
from apps.presentations.models import Choice, Presentation, Question
from apps.tenants.models import Tenant


class SmartFlowTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("smart@example.test", "safe-password")
        tenant = Tenant.objects.create(name="Smart", slug="smart")
        presentation = Presentation.objects.create(tenant=tenant, author=user, title="Fluxo", status=Presentation.Status.READY)
        for order in range(2):
            q = Question.objects.create(presentation=presentation, text=f"Pergunta {order}", order=order)
            Choice.objects.create(question=q, text="Sim", order=0)
            Choice.objects.create(question=q, text="Não", order=1)
        self.live = create_session(presentation, user)

    def present(self):
        participant, _ = join_session(self.live.pk)
        touch(self.live.pk, participant.pk, "tab-one")
        return participant

    def test_presence_counts_unique_identity_and_expires(self):
        participant = self.present()
        now = time.time()
        touch(self.live.pk, participant.pk, "tab-two", now=now)
        self.assertEqual(online_count(self.live.pk), 1)
        remove(self.live.pk, participant.pk, "tab-one")
        self.assertEqual(online_count(self.live.pk, now=now + 1), 1)
        self.assertEqual(online_count(self.live.pk, now=now + 40), 0)

    def test_http_and_websocket_presence_count_once_with_distinct_ttls(self):
        participant = self.present()
        now = time.time()
        touch(self.live.pk, participant.pk, "http", now=now, ttl=HTTP_TTL)
        touch(self.live.pk, participant.pk, "ws-channel", now=now)
        self.assertEqual(online_count(self.live.pk, now=now + 1), 1)
        self.assertEqual(online_count(self.live.pk, now=now + 40), 1)
        self.assertEqual(online_count(self.live.pk, now=now + HTTP_TTL + 1), 0)

    def test_eligibility_freezes_and_late_joiner_cannot_vote(self):
        early = self.present()
        configure_session(self.live.pk, mode="all_answered")
        transition(self.live.pk, "start")
        self.live.refresh_from_db()
        self.assertEqual(EligibleParticipant.objects.filter(question=self.live.current_question).count(), 1)
        remove(self.live.pk, early.pk, "tab-one")
        late, _ = join_session(self.live.pk)
        touch(self.live.pk, late.pk, "late")
        self.assertEqual(EligibleParticipant.objects.filter(question=self.live.current_question).count(), 1)
        choice = self.live.current_question.choices.first()
        with self.assertRaises(ValidationError):
            record_response(self.live.pk, late.pk, choice.pk)
        record_response(self.live.pk, early.pk, choice.pk)
        self.live.refresh_from_db()
        self.assertEqual(self.live.current_question.order, 1)
        self.assertEqual(EligibleParticipant.objects.filter(question=self.live.current_question).count(), 1)
        self.assertEqual(EligibleParticipant.objects.filter(question=self.live.current_question, participant=late).count(), 1)

    def test_last_eligible_vote_advances_once_and_finishes_last_question(self):
        participant = self.present()
        configure_session(self.live.pk, mode="all_answered")
        transition(self.live.pk, "start")
        self.live.refresh_from_db()
        first = self.live.current_question.choices.first()
        record_response(self.live.pk, participant.pk, first.pk)
        self.live.refresh_from_db()
        self.assertEqual(self.live.current_question.order, 1)
        with self.assertRaises(SessionChoice.DoesNotExist):
            record_response(self.live.pk, participant.pk, first.pk)
        second = self.live.current_question.choices.first()
        record_response(self.live.pk, participant.pk, second.pk)
        self.live.refresh_from_db()
        self.assertEqual(self.live.state, LiveSession.State.FINISHED)
        self.assertEqual(Response.objects.filter(session=self.live).count(), 2)

    def test_no_eligible_never_auto_advances(self):
        configure_session(self.live.pk, mode="all_answered")
        transition(self.live.pk, "start")
        self.live.refresh_from_db()
        self.assertEqual(self.live.state, LiveSession.State.OPEN)
        self.assertEqual(EligibleParticipant.objects.filter(question=self.live.current_question).count(), 0)
        transition(self.live.pk, "close")
        transition(self.live.pk, "next")
        self.live.refresh_from_db()
        self.assertEqual(self.live.current_question.order, 1)

    def test_timeout_is_persisted_and_idempotent(self):
        self.present()
        configure_session(self.live.pk, mode="timer", timeout_seconds=5)
        transition(self.live.pk, "start")
        self.live.refresh_from_db()
        deadline = self.live.question_deadline
        self.assertIsNotNone(deadline)
        self.assertFalse(process_deadline(self.live.pk, now=deadline - timedelta(seconds=1)))
        self.assertTrue(process_deadline(self.live.pk, now=deadline + timedelta(seconds=1)))
        self.assertFalse(process_deadline(self.live.pk, now=deadline + timedelta(seconds=1)))
        self.live.refresh_from_db()
        self.assertEqual(self.live.current_question.order, 1)

    def test_timeout_without_eligible_waits_for_manual_control(self):
        configure_session(self.live.pk, mode="timer", timeout_seconds=5)
        transition(self.live.pk, "start")
        self.live.refresh_from_db()
        self.assertTrue(process_deadline(self.live.pk, now=self.live.question_deadline + timedelta(seconds=1)))
        self.live.refresh_from_db()
        self.assertEqual(self.live.state, LiveSession.State.OPEN)
        self.assertIsNone(self.live.question_deadline)

    def test_manual_deadline_closes_without_advancing(self):
        self.present()
        configure_session(self.live.pk, mode="manual", timeout_seconds=10, finish_after_last=False)
        transition(self.live.pk, "start")
        self.live.refresh_from_db()
        self.assertTrue(process_deadline(self.live.pk, now=self.live.question_deadline + timedelta(seconds=1)))
        self.live.refresh_from_db()
        self.assertEqual(self.live.state, LiveSession.State.CLOSED)
        self.assertEqual(self.live.current_question.order, 0)

    def test_smartflow_without_deadline_still_advances_on_last_vote(self):
        participant = self.present()
        configure_session(self.live.pk, mode="all_answered", timeout_seconds=None)
        transition(self.live.pk, "start")
        self.live.refresh_from_db()
        self.assertIsNone(self.live.question_deadline)
        record_response(self.live.pk, participant.pk, self.live.current_question.choices.first().pk)
        self.live.refresh_from_db()
        self.assertEqual(self.live.current_question.order, 1)

    def test_auto_results_wait_for_persisted_display_deadline(self):
        participant = self.present()
        configure_session(self.live.pk, mode="all_answered", publish_results=True)
        transition(self.live.pk, "start")
        self.live.refresh_from_db()
        record_response(self.live.pk, participant.pk, self.live.current_question.choices.first().pk)
        self.live.refresh_from_db()
        self.assertEqual(self.live.state, LiveSession.State.RESULTS)
        self.assertTrue(self.live.show_results)
        self.assertIsNotNone(self.live.question_deadline)
        process_deadline(self.live.pk, now=self.live.question_deadline + timedelta(seconds=1))
        self.live.refresh_from_db()
        self.assertEqual(self.live.current_question.order, 1)

    def test_events_are_not_published_before_commit(self):
        layer = type("Layer", (), {"group_send": AsyncMock()})()
        with patch("apps.live_sessions.events.get_channel_layer", return_value=layer):
            with self.captureOnCommitCallbacks(execute=True):
                configure_session(self.live.pk, mode="all_answered")
                self.assertEqual(layer.group_send.await_count, 0)
        self.assertEqual(layer.group_send.await_count, 3)
        for call in layer.group_send.await_args_list:
            self.assertNotIn("choice", call.args[1])
