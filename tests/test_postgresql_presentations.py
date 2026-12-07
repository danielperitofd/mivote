"""Concurrency gates for the dedicated PostgreSQL test database; skipped in SQLite."""

from concurrent.futures import ThreadPoolExecutor
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.test import TransactionTestCase

from apps.presentations.models import Choice, Presentation, Question
from apps.presentations.services import add_choice, create_question
from apps.tenants.models import Tenant


@skipUnless(connection.vendor == "postgresql", "PostgreSQL exclusivo de homologação")
class PostgreSQLPresentationConcurrencyTests(TransactionTestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("presenter@example.test", "safe-password")
        tenant = Tenant.objects.create(name="Teste", slug="presentation-concurrency")
        self.presentation = Presentation.objects.create(tenant=tenant, author=user, title="Concorrência")

    def _create_question(self, text):
        try:
            return create_question(self.presentation, text).pk
        finally:
            connections.close_all()

    def test_concurrent_question_creation_keeps_unique_dense_order(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            ids = list(pool.map(self._create_question, ["Pergunta A", "Pergunta B"]))
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(list(Question.objects.filter(presentation=self.presentation).values_list("order", flat=True)), [0, 1])

    def test_concurrent_choice_addition_respects_maximum(self):
        question = create_question(self.presentation)
        for number in range(3):
            add_choice(question, f"Extra {number}")

        def add(text):
            try:
                try:
                    add_choice(question, text)
                    return True
                except Exception as exc:
                    from django.core.exceptions import ValidationError
                    if isinstance(exc, ValidationError):
                        return False
                    raise
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(add, ["Concorrente A", "Concorrente B"]))
        self.assertEqual(sorted(outcomes), [False, True])
        self.assertEqual(Choice.objects.filter(question=question).count(), 6)
