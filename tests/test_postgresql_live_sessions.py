"""Executar apenas no PostgreSQL isolado, após autorização expressa."""

from concurrent.futures import ThreadPoolExecutor
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection, connections
from django.test import TransactionTestCase

from apps.live_sessions.models import LiveSession, Response
from apps.live_sessions.presence import touch
from apps.live_sessions.services import create_session, join_session, record_response, transition
from apps.presentations.models import Choice, Presentation, Question
from apps.tenants.models import Tenant


@skipUnless(connection.vendor == "postgresql", "PostgreSQL exclusivo de homologação")
class PostgreSQLLiveConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("live-concurrent@example.test", "safe-password")
        self.tenant = Tenant.objects.create(name="Concorrência", slug="live-concurrency")
        self.presentation = Presentation.objects.create(tenant=self.tenant, author=self.user, title="Concorrência", status=Presentation.Status.READY)
        question = Question.objects.create(presentation=self.presentation, text="Pergunta", order=0)
        for order in range(2):
            Choice.objects.create(question=question, text=f"Alternativa {order}", order=order)

    def _create(self, _):
        try:
            return create_session(self.presentation, self.user).pin
        finally:
            connections.close_all()

    def test_parallel_sessions_have_distinct_pins(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            pins = list(pool.map(self._create, range(2)))
        self.assertEqual(len(set(pins)), 2)
        self.assertEqual(LiveSession.objects.count(), 2)

    def test_parallel_votes_create_one_response(self):
        live = create_session(self.presentation, self.user)
        participant, _ = join_session(live.pk)
        touch(live.pk, participant.pk, "pg-concurrency-test")
        transition(live.pk, "start")
        live.refresh_from_db()
        choice = live.current_question.choices.first()

        def vote(_):
            try:
                try:
                    record_response(live.pk, participant.pk, choice.pk)
                    return True
                except ValidationError:
                    return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(vote, range(2)))
        self.assertEqual(sorted(outcomes), [False, True])
        self.assertEqual(Response.objects.filter(participant=participant).count(), 1)
