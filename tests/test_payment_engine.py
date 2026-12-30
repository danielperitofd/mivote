"""Financial tests use local fixtures and mocked Stripe calls only."""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.billing.models import (BillingCustomer, BillingEvent, BillingInvoice, BillingPayment, BillingSubscription,
                                 CheckoutAttempt, Plan, PlanPrice, StripePriceReference)
from apps.billing.payment_services import (process_event, reserve_checkout, validate_reference,
                                           reconcile_subscription, start_checkout, expire_paid_terms)
from apps.tenants.models import Membership, Tenant


@override_settings(MIVOTE_STRIPE_ENABLED=True, MIVOTE_STRIPE_ENVIRONMENT="test",
                   MIVOTE_STRIPE_RETURN_ORIGIN="https://example.invalid")
class PaymentEngineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("buyer@example.invalid", "pass")
        EmailAddress.objects.create(user=cls.user, email=cls.user.email, verified=True, primary=True)
        cls.free = Plan.objects.create(code="free", name="Free", is_published=True)
        cls.pro = Plan.objects.create(code="pro", name="Pro", is_published=True)
        cls.price = PlanPrice.objects.create(plan=cls.pro, currency="BRL", period="month", amount=Decimal("29.90"))
        cls.reference = StripePriceReference.objects.create(local_price=cls.price, environment="test",
            product_id="prod_test", price_id="price_test", currency="BRL", period="month", amount=Decimal("29.90"))
        cls.tenant = Tenant.objects.create(name="Equipe", slug="payment-team", plan=cls.free)
        Membership.objects.create(user=cls.user, tenant=cls.tenant, role=Membership.Role.OWNER)

    def setUp(self):
        self.client.force_login(self.user)
        session = self.client.session
        session["active_tenant_id"] = str(self.tenant.pk)
        session.save()

    def remote_subscription(self, status="active"):
        start = int((timezone.now() - timedelta(days=1)).timestamp())
        end = int((timezone.now() + timedelta(days=29)).timestamp())
        return {"id": "sub_test", "customer": "cus_test", "livemode": False,
            "status": status, "metadata": {"tenant_id": str(self.tenant.pk)},
            "items": {"data": [{"price": {"id": "price_test", "currency": "brl", "unit_amount": 2990},
                                "current_period_start": start, "current_period_end": end}]}}

    def remote_invoice(self):
        return {"id": "in_test", "customer": "cus_test", "subscription": "sub_test", "livemode": False,
                "currency": "brl", "status": "paid", "collection_method": "charge_automatically", "billing_reason": "subscription_create",
                "paid_out_of_band": False, "amount_due": 2990, "amount_paid": 2990,
                "payments": {"data": [{"id": "inpay_test", "status": "paid", "amount_paid": 2990}]},
                "lines": {"data": [{"period": {"end": int((timezone.now() + timedelta(days=29)).timestamp())},
                    "parent": {"subscription_item_details": {"subscription": "sub_test"}},
                    "pricing": {"price_details": {"price": "price_test", "product": "prod_test"}},
                    "quantity": 1}], "has_more": False},
                "status_transitions": {"paid_at": int(timezone.now().timestamp())}}

    def test_disabled_post_only_and_signature(self):
        with override_settings(MIVOTE_STRIPE_ENABLED=False):
            self.assertEqual(self.client.post(reverse("billing_checkout")).status_code, 404)
            self.assertEqual(self.client.post(reverse("stripe_webhook"), b"{}", content_type="application/json").status_code, 404)
            call_command("reconcile_billing")
        self.assertEqual(self.client.get(reverse("billing_checkout")).status_code, 405)
        with patch("apps.billing.stripe_gateway.verify_event", side_effect=ValueError):
            self.assertEqual(self.client.post(reverse("stripe_webhook"), b"{}", content_type="application/json").status_code, 400)
        self.assertFalse(BillingEvent.objects.exists())

    def test_signed_webhook_updates_only_matching_checkout(self):
        BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        attempt = CheckoutAttempt.objects.create(tenant=self.tenant, user=self.user,
            price_reference=self.reference, environment="test", idempotency_key="checkout-signed",
            external_session_id="cs_signed", status="open")
        event = {"id": "evt_signed", "type": "checkout.session.completed", "livemode": False,
                 "data": {"object": {"id": "cs_signed", "customer": "cus_test", "livemode": False,
                                     "client_reference_id": str(self.tenant.pk), "subscription": "sub_signed"}}}
        remote_checkout = {**event["data"]["object"], "mode": "subscription", "status": "complete"}
        with patch("apps.billing.stripe_gateway.verify_event", return_value=event) as verify, \
             patch("apps.billing.stripe_gateway.retrieve_checkout", return_value=remote_checkout):
            response = self.client.post(reverse("stripe_webhook"), b'{"safe":true}',
                                        content_type="application/json", HTTP_STRIPE_SIGNATURE="test-signature")
        self.assertEqual(response.status_code, 200)
        verify.assert_called_once_with(b'{"safe":true}', "test-signature")
        attempt.refresh_from_db()
        self.assertEqual(attempt.external_subscription_id, "sub_signed")
        self.assertEqual(attempt.status, "completed")

    def test_price_validation_and_duplicate_checkout(self):
        with patch("apps.billing.stripe_gateway.retrieve_price", return_value={
            "active": True, "livemode": False, "product": "prod_test", "currency": "brl",
            "unit_amount": 2990, "recurring": {"interval": "month"}}):
            validate_reference(self.reference)
        with patch("apps.billing.stripe_gateway.retrieve_price", return_value={
            "active": True, "livemode": False, "product": "prod_test", "currency": "usd",
            "unit_amount": 2990, "recurring": {"interval": "month"}}):
            with self.assertRaises(ValidationError):
                validate_reference(self.reference)
        reserve_checkout(self.tenant.pk, self.user, self.reference.pk)
        with self.assertRaises(ValidationError):
            reserve_checkout(self.tenant.pk, self.user, self.reference.pk)
        self.assertEqual(CheckoutAttempt.objects.count(), 1)

    def test_checkout_network_uncertainty_blocks_second_charge_attempt(self):
        attempt = reserve_checkout(self.tenant.pk, self.user, self.reference.pk)
        price = {"active": True, "livemode": False, "product": "prod_test", "currency": "brl",
                 "unit_amount": 2990, "recurring": {"interval": "month"}}
        with patch("apps.billing.stripe_gateway.retrieve_price", return_value=price), \
             patch("apps.billing.stripe_gateway.create_customer", return_value={"id": "cus_test", "livemode": False,
                 "metadata": {"tenant_id": str(self.tenant.pk)}}), \
             patch("apps.billing.stripe_gateway.create_checkout", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                start_checkout(attempt)
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, "uncertain")
        with self.assertRaises(ValidationError):
            reserve_checkout(self.tenant.pk, self.user, self.reference.pk)

    def test_checkout_uses_server_price_and_hosted_stripe_url(self):
        attempt = reserve_checkout(self.tenant.pk, self.user, self.reference.pk)
        price = {"active": True, "livemode": False, "product": "prod_test", "currency": "brl",
                 "unit_amount": 2990, "recurring": {"interval": "month"}}
        customer = {"id": "cus_test", "livemode": False, "metadata": {"tenant_id": str(self.tenant.pk)}}
        with patch("apps.billing.stripe_gateway.retrieve_price", return_value=price), \
             patch("apps.billing.stripe_gateway.create_customer", return_value=customer), \
             patch("apps.billing.stripe_gateway.create_checkout", return_value={
                 "id": "cs_test", "url": "https://checkout.stripe.com/c/pay/test"}) as create:
            self.assertEqual(start_checkout(attempt), "https://checkout.stripe.com/c/pay/test")
        self.assertEqual(create.call_args.args[1], "price_test")
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, "open")

    def test_cross_tenant_and_csrf(self):
        other = Tenant.objects.create(name="Outro", slug="other-payment", plan=self.free)
        session = self.client.session
        session["active_tenant_id"] = str(other.pk)
        session.save()
        self.assertEqual(self.client.post(reverse("billing_checkout"), {"price_reference": self.reference.pk}).status_code, 404)
        protected = Client(enforce_csrf_checks=True)
        protected.force_login(self.user)
        self.assertEqual(protected.post(reverse("billing_checkout"), {"price_reference": self.reference.pk}).status_code, 403)

    def test_plan_page_shows_only_authorized_payment_actions(self):
        response = self.client.get(reverse("my_plan"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Contratar com cartão")
        Membership.objects.filter(tenant=self.tenant, user=self.user).update(role=Membership.Role.PRESENTER)
        response = self.client.get(reverse("my_plan"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Contratar com cartão")
        self.assertEqual(self.client.post(reverse("billing_checkout"), {"price_reference": self.reference.pk}).status_code, 404)

    def test_checkout_success_is_not_payment_and_paid_invoice_is_idempotent(self):
        BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        CheckoutAttempt.objects.create(tenant=self.tenant, user=self.user, price_reference=self.reference,
            environment="test", idempotency_key="checkout-test", external_session_id="cs_test", status="open")
        checkout_event = {"id": "evt_checkout", "type": "checkout.session.completed", "livemode": False,
            "data": {"object": {"id": "cs_test"}}}
        remote_checkout = {"id": "cs_test", "customer": "cus_test", "client_reference_id": str(self.tenant.pk),
                           "livemode": False, "subscription": "sub_test", "mode": "subscription", "status": "complete"}
        with patch("apps.billing.stripe_gateway.retrieve_checkout", return_value=remote_checkout):
            process_event(checkout_event)
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.plan_id, self.free.pk)
        with self.assertRaises(ValidationError):
            reserve_checkout(self.tenant.pk, self.user, self.reference.pk)
        paid = {"id": "evt_paid", "type": "invoice.paid", "livemode": False, "data": {"object": {
            "id": "in_test", "customer": "cus_test", "subscription": "sub_test", "livemode": False,
            "currency": "brl", "status": "paid", "amount_due": 2990, "amount_paid": 2990}}}
        with patch("apps.billing.stripe_gateway.retrieve_subscription", return_value=self.remote_subscription()), \
             patch("apps.billing.stripe_gateway.retrieve_invoice", return_value=self.remote_invoice()):
            process_event(paid)
            process_event(paid)
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.plan_id, self.pro.pk)
        self.assertEqual(BillingSubscription.objects.count(), 1)
        self.assertEqual(BillingInvoice.objects.count(), 1)
        self.assertEqual(BillingInvoice.objects.get().payments.count(), 1)

    def test_invoice_before_checkout_is_retried_without_early_upgrade(self):
        BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        attempt = CheckoutAttempt.objects.create(tenant=self.tenant, user=self.user,
            price_reference=self.reference, environment="test", idempotency_key="checkout-late",
            external_session_id="cs_late", status="open")
        paid = {"id": "evt_late", "type": "invoice.paid", "livemode": False,
                "data": {"object": {"id": "in_test"}}}
        with patch("apps.billing.stripe_gateway.retrieve_subscription", return_value=self.remote_subscription()), \
             patch("apps.billing.stripe_gateway.retrieve_invoice", return_value=self.remote_invoice()):
            with self.assertRaises(RuntimeError):
                process_event(paid)
            self.tenant.refresh_from_db()
            self.assertEqual(self.tenant.plan_id, self.free.pk)
            from apps.billing.payment_services import reconcile_checkout
            reconcile_checkout(attempt, {"customer": "cus_test", "client_reference_id": str(self.tenant.pk),
                "livemode": False, "subscription": "sub_test", "mode": "subscription", "status": "complete"}, "completed")
            process_event(paid)
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.plan_id, self.pro.pk)

    def test_live_event_rejected_and_manual_override_survives(self):
        with self.assertRaises(ValidationError):
            process_event({"id": "evt_live", "type": "invoice.paid", "livemode": True,
                           "data": {"object": {"id": "in_live"}}})
        customer = BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        BillingSubscription.objects.create(tenant=self.tenant, customer=customer, price_reference=self.reference,
            external_id="sub_test", status="active", prior_plan=self.free, applied_plan=self.pro)
        enterprise = Plan.objects.create(code="enterprise", name="Enterprise")
        self.tenant.plan = enterprise
        self.tenant.save(update_fields=["plan"])
        reconcile_subscription(self.remote_subscription(status="canceled"))
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.plan_id, enterprise.pk)

    def test_expired_paid_term_returns_to_free_without_deleting_data(self):
        customer = BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        subscription = BillingSubscription.objects.create(tenant=self.tenant, customer=customer,
            price_reference=self.reference, external_id="sub_test", status="past_due",
            prior_plan=self.free, applied_plan=self.pro,
            paid_through=timezone.now() - timedelta(seconds=1))
        self.tenant.plan = self.pro
        self.tenant.save(update_fields=["plan"])
        from apps.presentations.models import Presentation
        Presentation.objects.create(tenant=self.tenant, author=self.user, title="Preservada")
        self.assertEqual(expire_paid_terms(), 1)
        self.assertEqual(expire_paid_terms(), 0)
        self.tenant.refresh_from_db()
        subscription.refresh_from_db()
        self.assertEqual(self.tenant.plan_id, self.free.pk)
        self.assertIsNone(subscription.applied_plan_id)
        self.assertEqual(Presentation.objects.filter(tenant=self.tenant).count(), 1)

    def test_cancel_at_period_end_preserves_paid_vigency(self):
        customer = BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        subscription = BillingSubscription.objects.create(tenant=self.tenant, customer=customer,
            price_reference=self.reference, external_id="sub_test", status="active",
            prior_plan=self.free, applied_plan=self.pro,
            paid_through=timezone.now() + timedelta(days=20))
        self.tenant.plan = self.pro
        self.tenant.save(update_fields=["plan"])
        remote = self.remote_subscription()
        remote["cancel_at_period_end"] = True
        reconcile_subscription(remote)
        subscription.refresh_from_db()
        self.tenant.refresh_from_db()
        self.assertTrue(subscription.cancel_at_period_end)
        self.assertEqual(self.tenant.plan_id, self.pro.pk)

    def test_failed_renewal_does_not_extend_paid_vigency(self):
        customer = BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        paid_until = timezone.now() + timedelta(days=3)
        subscription = BillingSubscription.objects.create(tenant=self.tenant, customer=customer,
            price_reference=self.reference, external_id="sub_test", status="active",
            prior_plan=self.free, applied_plan=self.pro, paid_through=paid_until)
        self.tenant.plan = self.pro
        self.tenant.save(update_fields=["plan"])
        reconcile_subscription(self.remote_subscription(status="past_due"))
        subscription.refresh_from_db()
        self.assertEqual(subscription.paid_through, paid_until)
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.plan_id, self.pro.pk)

    def test_invoice_mismatch_does_not_grant_and_is_retryable(self):
        BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        bad_invoice = self.remote_invoice()
        bad_invoice["lines"]["data"][0]["pricing"]["price_details"]["price"] = "price_other"
        event = {"id": "evt_bad_invoice", "type": "invoice.paid", "livemode": False,
                 "data": {"object": {"id": "in_test"}}}
        with patch("apps.billing.stripe_gateway.retrieve_subscription", return_value=self.remote_subscription()), \
             patch("apps.billing.stripe_gateway.retrieve_invoice", return_value=bad_invoice):
            with self.assertRaises(ValidationError):
                process_event(event)
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.plan_id, self.free.pk)
        self.assertFalse(BillingInvoice.objects.exists())
        self.assertEqual(BillingEvent.objects.get(external_id="evt_bad_invoice").status, "failed")

    def test_financial_metrics_require_reconciled_payment_and_separate_currency(self):
        from apps.billing.finance import financial_snapshot
        empty = financial_snapshot()
        self.assertEqual(empty["live"]["BRL"]["received"], Decimal("0.00"))
        customer = BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        subscription = BillingSubscription.objects.create(tenant=self.tenant, customer=customer,
            price_reference=self.reference, external_id="sub_test", status="active",
            paid_through=timezone.now() + timedelta(days=29))
        BillingInvoice.objects.create(subscription=subscription, external_id="in_test", currency="BRL",
            amount_due_minor=2990, amount_paid_minor=2990, status="paid", paid_at=timezone.now())
        data = financial_snapshot()
        self.assertEqual(data["test"]["BRL"]["mrr"], Decimal("29.90"))
        self.assertEqual(data["test"]["BRL"]["received"], Decimal("29.90"))
        self.assertEqual(data["live"]["BRL"]["received"], Decimal("0.00"))
        self.assertEqual(data["test"]["USD"]["received"], Decimal("0.00"))

    def test_financial_period_filters_receipts_without_changing_current_contracts(self):
        from apps.billing.finance import financial_snapshot
        now = timezone.now()
        customer = BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        subscription = BillingSubscription.objects.create(tenant=self.tenant, customer=customer,
            price_reference=self.reference, external_id="sub_test", status="active",
            paid_through=now + timedelta(days=29))
        BillingInvoice.objects.create(subscription=subscription, external_id="in_old", currency="BRL",
            amount_paid_minor=2990, status="paid", paid_at=now - timedelta(days=40))
        BillingInvoice.objects.create(subscription=subscription, external_id="in_new", currency="BRL",
            amount_paid_minor=2990, status="paid", paid_at=now)
        BillingInvoice.objects.create(subscription=subscription, external_id="in_undated", currency="BRL",
            amount_paid_minor=2990, status="paid")
        values = financial_snapshot(paid_from=now - timedelta(days=7), paid_until=now + timedelta(days=1))["test"]["BRL"]
        self.assertEqual(values["received"], Decimal("29.90"))
        self.assertEqual(values["average_ticket"], Decimal("29.90"))
        self.assertEqual(values["active"], 1)
        self.assertEqual(values["mrr"], Decimal("29.90"))

    def test_subscription_and_payment_states_have_readable_labels(self):
        expected = {"incomplete": "Aguardando pagamento", "past_due": "Pagamento pendente",
                    "unpaid": "Pagamento não confirmado", "canceled": "Cancelada",
                    "incomplete_expired": "Expirada"}
        for status, label in expected.items():
            with self.subTest(status=status):
                self.assertEqual(BillingSubscription(status=status).status_label, label)
        self.assertEqual(BillingPayment(status="failed").status_label, "Recusado")
        self.assertEqual(BillingPayment(status="succeeded").status_label, "Aprovado")

    @override_settings(MIVOTE_STRIPE_ENABLED=False)
    def test_disabled_plan_page_shows_tenant_history_without_payment_actions(self):
        customer = BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        subscription = BillingSubscription.objects.create(tenant=self.tenant, customer=customer,
            price_reference=self.reference, external_id="sub_test", status="past_due")
        invoice = BillingInvoice.objects.create(subscription=subscription, external_id="in_test", currency="BRL",
            amount_due_minor=2990, status="open")
        BillingPayment.objects.create(invoice=invoice, external_id="pay_test", amount_minor=2990, status="failed")
        other = Tenant.objects.create(name="Outra equipe", slug="other-history", plan=self.free)
        other_customer = BillingCustomer.objects.create(tenant=other, environment="test", external_id="cus_other")
        BillingSubscription.objects.create(tenant=other, customer=other_customer,
            price_reference=self.reference, external_id="sub_other", status="canceled")
        response = self.client.get(reverse("my_plan"))
        self.assertContains(response, "Contratação online desabilitada")
        self.assertContains(response, "Pagamento pendente")
        self.assertContains(response, "Recusado")
        self.assertContains(response, "in_test")
        self.assertNotContains(response, "sub_other")
        self.assertNotContains(response, "Contratar com cartão")
        Membership.objects.filter(tenant=self.tenant, user=self.user).update(role=Membership.Role.PRESENTER)
        response = self.client.get(reverse("my_plan"))
        self.assertNotContains(response, "in_test")
        self.assertNotContains(response, "pay_test")

    def test_existing_contract_price_snapshot_survives_catalog_change(self):
        customer = BillingCustomer.objects.create(tenant=self.tenant, environment="test", external_id="cus_test")
        subscription = BillingSubscription.objects.create(tenant=self.tenant, customer=customer,
            price_reference=self.reference, external_id="sub_test", status="active")
        self.price.amount = Decimal("39.90")
        self.price.save(update_fields=["amount"])
        subscription.refresh_from_db()
        self.assertEqual(subscription.price_reference.amount, Decimal("29.90"))
        with self.assertRaises(ValidationError):
            validate_reference(self.reference)
