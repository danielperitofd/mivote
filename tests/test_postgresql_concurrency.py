"""Executar somente com config.settings.test_postgresql e banco dedicado."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import close_old_connections, connections
from django.test import TransactionTestCase
from unittest import skipUnless

from apps.billing.models import Plan
from apps.tenants.models import Membership, Tenant
from apps.tenants.services import provision_personal_tenant


@skipUnless(settings.SETTINGS_MODULE == "config.settings.test_postgresql", "Exige configuração PostgreSQL isolada")
class PostgreSQLProvisioningConcurrencyTests(TransactionTestCase):
    def make_user(self):
        email = f"test-{uuid4().hex}@example.test"
        user = get_user_model().objects.create_user(email, "safe-password")
        EmailAddress.objects.create(user=user, email=email, verified=True, primary=True)
        return user

    def run_concurrently(self, users):
        barrier = Barrier(len(users))

        def worker(user_id):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                user = get_user_model().objects.get(pk=user_id)
                return provision_personal_tenant(user).pk
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(users)) as pool:
            return list(pool.map(worker, [user.pk for user in users]))

    def test_same_user_gets_one_tenant_and_owner_membership(self):
        user = self.make_user()
        tenant_ids = self.run_concurrently([user, user])
        self.assertEqual(tenant_ids[0], tenant_ids[1])
        self.assertEqual(Tenant.objects.filter(personal_owner=user).count(), 1)
        self.assertEqual(Membership.objects.filter(tenant_id=tenant_ids[0], user=user).count(), 1)

    def test_different_users_share_one_free_catalog_entry(self):
        users = [self.make_user(), self.make_user()]
        tenant_ids = self.run_concurrently(users)
        self.assertNotEqual(tenant_ids[0], tenant_ids[1])
        self.assertEqual(Plan.objects.filter(code="free").count(), 1)
        self.assertEqual(Tenant.objects.filter(plan__code="free").count(), 2)
