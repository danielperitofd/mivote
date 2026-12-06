from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.test import TestCase
from django.urls import reverse

from apps.tenants.access import tenant_for_user
from apps.tenants.models import Membership, Tenant


class FoundationTests(TestCase):
    def test_health_is_minimal_and_get_only(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertEqual(self.client.post(reverse("health")).status_code, 405)

    def test_user_has_no_automatic_tenant_or_global_privilege(self):
        user = get_user_model().objects.create_user("presenter@example.test", "safe-password")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertFalse(Tenant.objects.exists())
        self.assertFalse(Membership.objects.exists())

    def test_tenant_lookup_rejects_cross_tenant_idor_and_role_mismatch(self):
        user = get_user_model().objects.create_user("a@example.test", "safe-password")
        other = get_user_model().objects.create_user("b@example.test", "safe-password")
        owned = Tenant.objects.create(name="A", slug="tenant-a")
        foreign = Tenant.objects.create(name="B", slug="tenant-b")
        Membership.objects.create(tenant=owned, user=user, role=Membership.Role.ANALYST)
        Membership.objects.create(tenant=foreign, user=other, role=Membership.Role.OWNER)

        self.assertEqual(tenant_for_user(user, owned.pk), owned)
        with self.assertRaises(Http404):
            tenant_for_user(user, foreign.pk)
        with self.assertRaises(Http404):
            tenant_for_user(user, owned.pk, roles=[Membership.Role.OWNER])
        with self.assertRaises(PermissionDenied):
            tenant_for_user(type("Anonymous", (), {"is_authenticated": False})(), owned.pk)

    def test_inactive_membership_or_tenant_is_denied(self):
        user = get_user_model().objects.create_user("a@example.test", "safe-password")
        tenant = Tenant.objects.create(name="A", slug="tenant-a")
        membership = Membership.objects.create(tenant=tenant, user=user, role=Membership.Role.OWNER)
        membership.is_active = False
        membership.save()
        with self.assertRaises(Http404):
            tenant_for_user(user, tenant.pk)
        membership.is_active = True
        membership.save()
        tenant.is_active = False
        tenant.save()
        with self.assertRaises(Http404):
            tenant_for_user(user, tenant.pk)
