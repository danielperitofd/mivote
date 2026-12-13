from unittest.mock import patch
from types import SimpleNamespace

from allauth.account.models import EmailAddress
from allauth.account.signals import user_logged_in
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from apps.accounts.adapters import MiVoteSocialAccountAdapter
from apps.accounts.admin import UserCreationForm
from apps.billing.models import Feature, Plan, PlanFeature
from apps.tenants.models import Membership, Tenant
from apps.tenants.services import provision_personal_tenant


class IdentityTenantTests(TestCase):
    def setUp(self):
        self.user_model = get_user_model()

    def verified(self, email="presenter@example.test"):
        user = self.user_model.objects.create_user(email, "safe-password")
        EmailAddress.objects.create(user=user, email=email, verified=True, primary=True)
        return user

    def test_verified_login_provisions_once_with_free_owner_and_no_admin(self):
        user = self.verified()
        request = RequestFactory().get("/")
        user_logged_in.send(sender=self.user_model, request=request, user=user)
        user_logged_in.send(sender=self.user_model, request=request, user=user)
        tenant = Tenant.objects.get(personal_owner=user)
        self.assertEqual(Tenant.objects.count(), 1)
        self.assertEqual(Membership.objects.count(), 1)
        self.assertEqual(tenant.memberships.get(user=user).role, Membership.Role.OWNER)
        self.assertEqual(tenant.plan.code, "free")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_deleted_owner_membership_is_not_recreated(self):
        user = self.verified()
        tenant = provision_personal_tenant(user)
        Membership.objects.filter(tenant=tenant, user=user).delete()
        tenant.plan = None
        tenant.save(update_fields=["plan"])
        with self.assertRaises(PermissionDenied):
            provision_personal_tenant(user)
        user_logged_in.send(sender=self.user_model, request=RequestFactory().get("/"), user=user)
        tenant.refresh_from_db()
        self.assertIsNone(tenant.plan_id)
        self.assertFalse(tenant.memberships.filter(user=user).exists())
        self.client.force_login(user)
        self.assertEqual(self.client.post(reverse("select_tenant"), {"tenant_id": str(tenant.pk)}).status_code, 404)
        self.assertFalse(tenant.memberships.filter(user=user).exists())

    def test_existing_owner_with_missing_plan_receives_free(self):
        user = self.verified()
        tenant = provision_personal_tenant(user)
        tenant.plan = None
        tenant.save(update_fields=["plan"])
        self.assertEqual(provision_personal_tenant(user).pk, tenant.pk)
        tenant.refresh_from_db()
        self.assertEqual(tenant.plan.code, "free")
        self.assertEqual(tenant.memberships.get(user=user).role, Membership.Role.OWNER)

    def test_suspended_membership_is_not_reactivated_by_login_or_workspace(self):
        user = self.verified()
        tenant = provision_personal_tenant(user)
        membership = tenant.memberships.get(user=user)
        membership.is_active = False
        membership.save(update_fields=["is_active"])
        user_logged_in.send(sender=self.user_model, request=RequestFactory().get("/"), user=user)
        with self.assertRaises(PermissionDenied):
            provision_personal_tenant(user)
        membership.refresh_from_db()
        self.assertFalse(membership.is_active)
        self.client.force_login(user)
        self.assertNotContains(self.client.get(reverse("workspace")), tenant.name)
        self.assertEqual(self.client.post(reverse("select_tenant"), {"tenant_id": str(tenant.pk)}).status_code, 404)

    def test_suspended_tenant_is_not_reactivated_or_accessible(self):
        user = self.verified()
        tenant = provision_personal_tenant(user)
        tenant.is_active = False
        tenant.save(update_fields=["is_active"])
        with self.assertRaises(PermissionDenied):
            provision_personal_tenant(user)
        tenant.refresh_from_db()
        self.assertFalse(tenant.is_active)
        self.client.force_login(user)
        self.assertNotContains(self.client.get(reverse("workspace")), tenant.name)
        self.assertEqual(self.client.post(reverse("select_tenant"), {"tenant_id": str(tenant.pk)}).status_code, 404)

    def test_role_inconsistency_is_preserved_and_denied(self):
        user = self.verified()
        tenant = provision_personal_tenant(user)
        membership = tenant.memberships.get(user=user)
        membership.role = Membership.Role.ANALYST
        membership.save(update_fields=["role"])
        with self.assertRaises(PermissionDenied):
            provision_personal_tenant(user)
        membership.refresh_from_db()
        self.assertEqual(membership.role, Membership.Role.ANALYST)
        self.client.force_login(user)
        self.assertNotContains(self.client.get(reverse("workspace")), tenant.name)
        self.assertEqual(self.client.post(reverse("select_tenant"), {"tenant_id": str(tenant.pk)}).status_code, 404)

    def test_second_owner_on_personal_tenant_is_denied(self):
        user = self.verified()
        other = self.verified("other-owner@example.test")
        tenant = provision_personal_tenant(user)
        Membership.objects.create(tenant=tenant, user=other, role=Membership.Role.OWNER)
        with self.assertRaises(PermissionDenied):
            provision_personal_tenant(user)
        self.client.force_login(other)
        self.assertEqual(self.client.post(reverse("select_tenant"), {"tenant_id": str(tenant.pk)}).status_code, 404)

    def test_member_cannot_use_personal_tenant_with_suspended_owner(self):
        owner = self.verified()
        member = self.verified("member@example.test")
        tenant = provision_personal_tenant(owner)
        Membership.objects.create(tenant=tenant, user=member, role=Membership.Role.PRESENTER)
        Membership.objects.filter(tenant=tenant, user=owner).update(is_active=False)
        self.client.force_login(member)
        self.assertEqual(self.client.post(reverse("select_tenant"), {"tenant_id": str(tenant.pk)}).status_code, 404)
        response = self.client.get(reverse("workspace"))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(tenant.pk, [membership.tenant_id for membership in response.context["memberships"]])

    def test_paid_plan_is_preserved(self):
        user = self.verified()
        tenant = provision_personal_tenant(user)
        paid = Plan.objects.create(code="pro", name="Pro")
        tenant.plan = paid
        tenant.save(update_fields=["plan"])
        self.assertEqual(provision_personal_tenant(user).plan_id, paid.pk)

    def test_service_rechecks_status_and_email_after_user_lock(self):
        user = self.verified()
        user.is_active = False
        user.save(update_fields=["is_active"])
        with self.assertRaises(PermissionDenied):
            provision_personal_tenant(user)
        user.is_active = True
        user.save(update_fields=["is_active"])
        EmailAddress.objects.filter(user=user).update(verified=False)
        with self.assertRaises(PermissionDenied):
            provision_personal_tenant(user)
        self.assertFalse(Tenant.objects.exists())

    def test_provisioning_rolls_back_on_membership_error(self):
        user = self.verified()
        with patch("apps.tenants.services.Membership.objects.create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                provision_personal_tenant(user)
        self.assertFalse(Tenant.objects.exists())
        self.assertFalse(Plan.objects.exists())

    def test_admin_and_inactive_users_are_not_auto_provisioned(self):
        admin_user = self.user_model.objects.create_superuser("ceo@example.test", "safe-password")
        with self.assertRaises(PermissionDenied):
            provision_personal_tenant(admin_user)
        inactive = self.verified("inactive@example.test")
        inactive.is_active = False
        inactive.save(update_fields=["is_active"])
        with self.assertRaises(PermissionDenied):
            provision_personal_tenant(inactive)
        self.assertFalse(Tenant.objects.exists())

    def test_catalog_command_is_idempotent_without_commercial_values(self):
        call_command("init_plans", verbosity=0)
        call_command("init_plans", verbosity=0)
        self.assertEqual(set(Plan.objects.values_list("code", flat=True)), {"free", "pro", "premium", "enterprise"})
        self.assertTrue(Plan.objects.get(code="free").is_published)
        self.assertFalse(Plan.objects.get(code="pro").is_published)

    def test_workspace_redirect_protection_and_tenant_switch_idor(self):
        self.assertEqual(self.client.get(reverse("workspace")).status_code, 302)
        user = self.verified()
        other = self.verified("other@example.test")
        own = provision_personal_tenant(user)
        foreign = provision_personal_tenant(other)
        self.client.force_login(user)
        response = self.client.get(reverse("workspace"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, user.email)
        self.assertContains(response, own.plan.name)
        self.assertNotContains(response, other.email)
        self.assertEqual(self.client.post(reverse("select_tenant"), {"tenant_id": str(foreign.pk)}).status_code, 404)
        self.assertEqual(self.client.post(reverse("select_tenant"), {"tenant_id": str(own.pk)}).status_code, 302)
        self.assertEqual(self.client.session["active_tenant_id"], str(own.pk))
        self.assertEqual(self.client.get(reverse("select_tenant")).status_code, 405)

    def test_unverified_user_does_not_get_personal_tenant(self):
        user = self.user_model.objects.create_user("unverified@example.test", "safe-password")
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("workspace")).status_code, 200)
        self.assertFalse(Tenant.objects.exists())

    def test_admin_models_registered_and_password_hashed(self):
        for model in (self.user_model, Tenant, Membership, Plan, Feature, PlanFeature):
            self.assertIn(model, admin.site._registry)
        form = UserCreationForm(data={"email": "new@example.test", "password1": "safe-password", "password2": "safe-password"})
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()
        self.assertTrue(user.check_password("safe-password"))
        self.assertNotEqual(user.password, "safe-password")

    def test_admin_rejects_direct_and_bulk_owner_deletion(self):
        user = self.verified()
        tenant = provision_personal_tenant(user)
        membership = tenant.memberships.get(user=user)
        membership_admin = admin.site._registry[Membership]
        request = RequestFactory().post("/admin/tenants/membership/")
        request.user = self.user_model.objects.create_superuser("ceo@example.test", "safe-password")
        self.assertFalse(membership_admin.has_delete_permission(request, membership))
        with self.assertRaises(PermissionDenied):
            membership_admin.delete_model(request, membership)
        with self.assertRaises(PermissionDenied):
            membership_admin.delete_queryset(request, Membership.objects.filter(pk=membership.pk))
        self.assertTrue(Membership.objects.filter(pk=membership.pk).exists())

    @override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=True, MIVOTE_GOOGLE_LOGIN_ENABLED=True, SOCIALACCOUNT_AUTO_SIGNUP=True)
    def test_google_new_and_existing_identity_policy(self):
        adapter = MiVoteSocialAccountAdapter()
        request = RequestFactory().get("/")
        request.session = {}
        user = self.user_model(email="google@example.test")
        verified = EmailAddress(email=user.email, verified=True)
        social = SocialLogin(user=user, account=SocialAccount(provider="google", uid="google-subject"), email_addresses=[verified])
        self.assertTrue(adapter.is_auto_signup_allowed(request, social))
        social.email_addresses[0].verified = False
        self.assertFalse(adapter.is_auto_signup_allowed(request, social))
        social.email_addresses[0].verified = True
        adapter.save_user(request, social)
        self.assertFalse(user.has_usable_password())
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        from apps.accounts.models import CustomerProfile
        self.assertTrue(CustomerProfile.objects.filter(user=user).exists())
        social.account.user = user
        social.account.save()
        another = SocialLogin(user=self.user_model(email=user.email), account=SocialAccount(provider="google", uid="google-subject"))
        another.lookup()
        self.assertEqual(another.user.pk, user.pk)

    def test_google_auto_signup_requires_both_explicit_flags(self):
        adapter = MiVoteSocialAccountAdapter()
        request = RequestFactory().get("/")
        user = self.user_model(email="new-google@example.test")
        social = SocialLogin(user=user, account=SocialAccount(provider="google", uid="new-google-subject"), email_addresses=[EmailAddress(email=user.email, verified=True)])
        with override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=False, MIVOTE_GOOGLE_LOGIN_ENABLED=True):
            self.assertFalse(adapter.is_auto_signup_allowed(request, social))
        with override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=True, MIVOTE_GOOGLE_LOGIN_ENABLED=False):
            self.assertFalse(adapter.is_auto_signup_allowed(request, social))

    def test_existing_google_identity_can_login_with_public_signup_closed(self):
        user = self.verified("linked@example.test")
        account = SocialAccount.objects.create(user=user, provider="google", uid="linked-subject")
        social = SocialLogin(user=user, account=account)
        request = RequestFactory().get("/")
        with override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=False, MIVOTE_GOOGLE_LOGIN_ENABLED=True):
            self.assertIsNone(MiVoteSocialAccountAdapter().pre_social_login(request, social))
            self.assertFalse(MiVoteSocialAccountAdapter().is_auto_signup_allowed(request, social))

    def test_google_email_conflict_never_links_by_email(self):
        local = self.verified("collision@example.test")
        social = SocialLogin(
            user=self.user_model(email=local.email),
            account=SocialAccount(provider="google", uid="different-google-subject"),
            email_addresses=[EmailAddress(email=local.email, verified=True)],
            provider=SimpleNamespace(app=None, get_settings=lambda: {}),
        )
        social.lookup()
        self.assertFalse(social.is_existing)
        self.assertFalse(SocialAccount.objects.filter(user=local).exists())

    def test_disabled_linked_google_user_is_rejected(self):
        user = self.verified("disabled@example.test")
        user.is_active = False
        user.save(update_fields=["is_active"])
        social = SocialLogin(user=user, account=SocialAccount.objects.create(user=user, provider="google", uid="disabled-subject"))
        request = RequestFactory().get("/")
        with patch("apps.accounts.adapters.messages.error"):
            with self.assertRaises(ImmediateHttpResponse):
                MiVoteSocialAccountAdapter().pre_social_login(request, social)

    def test_login_redirect_and_logout_route(self):
        from django.conf import settings
        self.assertEqual(settings.LOGIN_REDIRECT_URL, reverse("workspace"))
        self.assertEqual(reverse("account_login"), "/accounts/login/")
        self.assertEqual(reverse("account_logout"), "/accounts/logout/")

    def test_logout_post_ends_session(self):
        user = self.verified("logout@example.test")
        self.client.force_login(user)
        self.assertEqual(self.client.post(reverse("account_logout")).status_code, 302)
        self.assertEqual(self.client.get(reverse("workspace")).status_code, 302)
