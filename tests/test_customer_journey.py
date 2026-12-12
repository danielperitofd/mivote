from allauth.account.models import EmailAddress, EmailConfirmationHMAC
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.test import Client
from django.urls import reverse
from unittest.mock import patch

from apps.accounts.models import CustomerProfile
from apps.billing.entitlements import feature_limit
from apps.tenants.models import Tenant
from apps.tenants.services import provision_personal_tenant


class CustomerJourneyTests(TestCase):
    def test_signup_closed_by_default_and_open_in_isolated_test(self):
        with override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=False):
            response = self.client.post(reverse("account_signup"), {
                "first_name": "Ana", "email": "ana@example.invalid",
                "password1": "Safer-test-password-123", "password2": "Safer-test-password-123",
            })
            self.assertNotEqual(response.status_code, 500)
            self.assertFalse(get_user_model().objects.filter(email="ana@example.invalid").exists())
        with override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=True):
            response = self.client.post(reverse("account_signup"), {
                "first_name": "Ana", "email": "ana@example.invalid",
                "password1": "Safer-test-password-123", "password2": "Safer-test-password-123",
            })
            self.assertIn(response.status_code, (200, 302))
            user = get_user_model().objects.get(email="ana@example.invalid")
            self.assertEqual(user.first_name, "Ana")
            self.assertTrue(CustomerProfile.objects.filter(user=user, completed_at__isnull=True).exists())
            self.assertFalse(Tenant.objects.filter(personal_owner=user).exists())
            self.assertTrue(mail.outbox)

    def test_onboarding_requires_verification_and_is_resumable(self):
        user = get_user_model().objects.create_user("jo@example.invalid", "Safer-test-password-123")
        CustomerProfile.objects.create(user=user)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("onboarding")).status_code, 403)
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        self.assertEqual(self.client.get(reverse("workspace")).status_code, 302)
        self.assertEqual(self.client.get(reverse("onboarding")).status_code, 200)
        self.client.post(reverse("onboarding"), {"display_name": "Jo", "organization": "Escola"})
        profile = CustomerProfile.objects.get(user=user)
        self.assertEqual(profile.step, 2)
        self.client.post(reverse("onboarding"), {"action": "pause"})
        profile.refresh_from_db()
        self.assertIsNotNone(profile.paused_at)
        self.assertEqual(self.client.get(reverse("workspace")).status_code, 200)
        self.assertContains(self.client.get(reverse("my_account")), "Retomar primeiros passos")
        self.client.get(reverse("onboarding"))
        profile.refresh_from_db()
        self.assertIsNone(profile.paused_at)
        self.client.post(reverse("onboarding"), {"purpose": "education"})
        profile.refresh_from_db()
        self.assertEqual(profile.step, 3)
        self.client.post(reverse("onboarding"), {"target": "workspace"})
        profile.refresh_from_db()
        self.assertIsNotNone(profile.completed_at)
        self.assertEqual(self.client.get(reverse("workspace")).status_code, 200)
        self.assertEqual(Tenant.objects.filter(personal_owner=user).count(), 1)
        tenant = provision_personal_tenant(user)
        self.assertEqual(tenant.plan.code, "free")
        self.assertFalse(feature_limit(tenant, "bulk_question_import")[0])

    def test_profile_updates_only_own_data_and_legacy_user_skips_onboarding(self):
        user = get_user_model().objects.create_user("old@example.invalid", "Safer-test-password-123")
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("workspace")).status_code, 200)
        self.client.post(reverse("my_account"), {"display_name": "Cliente", "organization": "Instituição", "purpose": "events"})
        profile = CustomerProfile.objects.get(user=user)
        self.assertEqual(profile.organization, "Instituição")
        self.assertIsNotNone(profile.completed_at)
        self.assertEqual(self.client.get(reverse("onboarding")).status_code, 302)

    def test_password_reset_does_not_reveal_unknown_account(self):
        response = self.client.post(reverse("account_reset_password"), {"email": "nobody@example.invalid"})
        self.assertIn(response.status_code, (200, 302))

    def test_email_confirmation_and_password_reset_use_allauth(self):
        user = get_user_model().objects.create_user("confirm@example.invalid", "Safer-test-password-123")
        address = EmailAddress.objects.create(user=user, email=user.email, verified=False, primary=True)
        self.assertFalse(Tenant.objects.filter(personal_owner=user).exists())
        url = reverse("account_confirm_email", args=[EmailConfirmationHMAC.create(address).key])
        self.client.post(url)
        address.refresh_from_db()
        self.assertTrue(address.verified)
        response = self.client.post(reverse("account_reset_password"), {"email": user.email})
        self.assertIn(response.status_code, (200, 302))
        self.assertTrue(any("senha" in item.subject.lower() for item in mail.outbox))

    def test_duplicate_signup_and_legal_acceptance(self):
        user = get_user_model().objects.create_user("taken@example.invalid", "Safer-test-password-123")
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        data = {"first_name": "Maria", "email": user.email,
                "password1": "Safer-test-password-123", "password2": "Safer-test-password-123"}
        with override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=True, MIVOTE_LEGAL_VERSION="v1", MIVOTE_LEGAL_TERMS_URL="/termos/", MIVOTE_LEGAL_PRIVACY_URL="/privacidade/"):
            self.client.post(reverse("account_signup"), data)
            self.assertEqual(get_user_model().objects.filter(email=user.email).count(), 1)
            data["email"] = "legal@example.invalid"
            invalid = self.client.post(reverse("account_signup"), data)
            self.assertContains(invalid, "Li e aceito", status_code=200)
            self.assertFalse(get_user_model().objects.filter(email=data["email"]).exists())
            data["legal_acceptance"] = "on"
            valid = self.client.post(reverse("account_signup"), data)
            self.assertIn(valid.status_code, (200, 302))
            self.assertEqual(get_user_model().objects.filter(email=data["email"]).count(), 1)
            profile = CustomerProfile.objects.get(user__email=data["email"])
            self.assertEqual(profile.accepted_legal_version, "v1")
            self.assertIsNotNone(profile.accepted_legal_at)

    def test_anonymous_participant_entry_stays_public(self):
        self.assertEqual(self.client.get(reverse("join")).status_code, 200)

    def test_signup_rolls_back_user_and_email_if_profile_creation_fails(self):
        data = {"first_name": "Ana", "email": "rollback@example.invalid",
                "password1": "Safer-test-password-123", "password2": "Safer-test-password-123"}
        with override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=True):
            with patch("apps.accounts.forms.CustomerProfile.objects.get_or_create", side_effect=RuntimeError("simulated")):
                with self.assertRaises(RuntimeError):
                    self.client.post(reverse("account_signup"), data)
        self.assertFalse(get_user_model().objects.filter(email=data["email"]).exists())
        self.assertFalse(EmailAddress.objects.filter(email=data["email"]).exists())

    def test_profile_and_onboarding_writes_require_login_and_csrf(self):
        self.assertEqual(self.client.post(reverse("my_account"), {}).status_code, 302)
        self.assertEqual(self.client.post(reverse("onboarding"), {}).status_code, 302)
        user = get_user_model().objects.create_user("csrf@example.invalid", "Safer-test-password-123")
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(user)
        self.assertEqual(strict.post(reverse("my_account"), {"display_name": "X"}).status_code, 403)
