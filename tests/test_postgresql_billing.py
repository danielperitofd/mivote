"""Run only with the explicitly approved isolated PostgreSQL test database."""
import threading
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from unittest import skipUnless

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import close_old_connections
from django.test import TransactionTestCase

from apps.presentations.models import Presentation, Question
from apps.presentations.services import create_presentation, create_question, duplicate_question
from apps.tenants.models import Tenant
from apps.tenants.services import provision_personal_tenant
from apps.billing.models import PlanFeature
from apps.billing.ceo_services import change_plan_feature


@skipUnless(settings.SETTINGS_MODULE == "config.settings.test_postgresql", "Homologação PostgreSQL isolada pendente")
class PostgreSQLQuotaConcurrencyTests(TransactionTestCase):
    def test_ceo_quota_change_serializes_with_creation(self):
        call_command("init_plans", stdout=StringIO())
        user = get_user_model().objects.create_user("ceo-race@example.invalid", "password")
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        ceo = get_user_model().objects.create_superuser("ceo-admin@example.invalid", "password")
        tenant = provision_personal_tenant(user)
        quota = PlanFeature.objects.get(plan=tenant.plan, feature__code="presentation_count")
        barrier = threading.Barrier(2)

        def create():
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                try:
                    create_presentation(tenant, user, title="Concorrente")
                    return "created"
                except ValidationError:
                    return "limited"
            finally:
                close_old_connections()

        def reduce():
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                change_plan_feature(ceo, quota.pk, {"enabled": True, "limit": 0}, "Redução autorizada")
                return "reduced"
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.submit(create), pool.submit(reduce)
            self.assertIn(first.result(timeout=10), {"created", "limited"})
            self.assertEqual(second.result(timeout=10), "reduced")
        self.assertLessEqual(Presentation.objects.filter(tenant=tenant).count(), 1)
        quota.refresh_from_db()
        self.assertEqual(quota.limit, 0)

    def test_nullable_plan_lock_and_question_race(self):
        user = get_user_model().objects.create_user("nullable-plan@example.invalid", "password")
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        tenant = provision_personal_tenant(user)
        tenant.plan = None
        tenant.save(update_fields=["plan"])
        presentation = create_presentation(tenant, user, title="Sem plano")
        first = create_question(presentation)
        self.assertEqual(first.presentation_id, presentation.pk)

        call_command("init_plans", stdout=StringIO())
        from apps.billing.models import Plan
        tenant.plan = Plan.objects.get(code="free")
        tenant.save(update_fields=["plan"])
        for _ in range(8):
            create_question(presentation)
        barrier = threading.Barrier(2)

        def attempt(duplicate):
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                if duplicate:
                    duplicate_question(first)
                else:
                    create_question(presentation)
                return "created"
            except ValidationError:
                return "limited"
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt, (False, True)))
        self.assertCountEqual(outcomes, ["created", "limited"])
        self.assertEqual(Question.objects.filter(presentation=presentation).count(), 10)

    def test_two_creations_at_last_slot_only_one_succeeds(self):
        call_command("init_plans", stdout=StringIO())
        user = get_user_model().objects.create_user("concurrency@example.invalid", "password")
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        tenant = provision_personal_tenant(user)
        for i in range(4):
            create_presentation(tenant, user, title=f"Preparação {i}")
        barrier = threading.Barrier(2)

        def attempt(index):
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                create_presentation(tenant, user, title=f"Concorrente {index}")
                return "created"
            except ValidationError:
                return "limited"
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt, range(2)))
        self.assertCountEqual(outcomes, ["created", "limited"])
        self.assertEqual(Presentation.objects.filter(tenant=tenant).count(), 5)
