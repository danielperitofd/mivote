"""Prepared for the owner's isolated PostgreSQL test environment; never runs on SQLite."""
import threading
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from unittest import skipUnless

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections
from django.test import TransactionTestCase, override_settings

from apps.billing.models import CheckoutAttempt, Plan, PlanPrice, StripePriceReference
from apps.billing.payment_services import reserve_checkout
from apps.tenants.models import Tenant


@skipUnless(settings.SETTINGS_MODULE == "config.settings.test_postgresql", "PostgreSQL isolado não autorizado nesta execução")
@override_settings(MIVOTE_STRIPE_ENVIRONMENT="test")
class PostgreSQLPaymentConcurrencyTests(TransactionTestCase):
    def test_two_checkout_reservations_share_one_tenant_lock(self):
        user = get_user_model().objects.create_user("pay-race@example.invalid", "pass")
        free = Plan.objects.create(code="free", name="Free")
        pro = Plan.objects.create(code="pro", name="Pro", is_published=True)
        tenant = Tenant.objects.create(name="Race", slug="pay-race", plan=free)
        price = PlanPrice.objects.create(plan=pro, currency="BRL", period="month", amount=Decimal("29.90"))
        reference = StripePriceReference.objects.create(local_price=price, environment="test",
            product_id="prod_test", price_id="price_test", currency="BRL", period="month", amount=Decimal("29.90"))
        barrier = threading.Barrier(2)

        def attempt():
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                try:
                    reserve_checkout(tenant.pk, user, reference.pk)
                    return "reserved"
                except ValidationError:
                    return "blocked"
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: attempt(), range(2)))
        self.assertCountEqual(outcomes, ["reserved", "blocked"])
        self.assertEqual(CheckoutAttempt.objects.filter(tenant=tenant).count(), 1)
