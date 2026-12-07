import os
import subprocess
import sys
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from config.dev_safety import validate_dev_target
from config.test_safety import validate_test_target


class DevelopmentSafetyTests(SimpleTestCase):
    def test_dev_target_rejects_production_and_wrong_database(self):
        valid = {"default": {
            "ENGINE": "django.db.backends.postgresql", "NAME": "mivote_dev_db",
            "USER": "mivote_dev_user", "PASSWORD": "test-placeholder",
            "HOST": "127.0.0.1", "PORT": "5432",
        }}
        validate_dev_target("config.settings.development", valid)
        for module, database in (
            ("config.settings.production", valid),
            ("config.settings.development", {"default": {**valid["default"], "NAME": "mivote_prod_db"}}),
            ("config.settings.development", {"default": {**valid["default"], "HOST": "db.example.test"}}),
        ):
            with self.assertRaises(ImproperlyConfigured):
                validate_dev_target(module, database)

    def test_automated_tests_reject_persistent_dev_database(self):
        database = {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": "mivote_dev_db"}}
        with self.assertRaises(ImproperlyConfigured):
            validate_test_target("config.settings.development", database)
        with self.assertRaises(ImproperlyConfigured):
            validate_test_target("config.settings.test", database)

    def test_development_settings_ignore_generic_postgres_target(self):
        environment = {**os.environ,
            "MIVOTE_DEV_SECRET_KEY": "test-dev-key", "MIVOTE_DEV_DB_PASSWORD": "test-dev-password",
            "POSTGRES_DB": "mivote_prod_db", "POSTGRES_USER": "prod_user",
            "POSTGRES_HOST": "prod.example.test", "POSTGRES_PORT": "6543",
            "DJANGO_SETTINGS_MODULE": "config.settings.development",
        }
        result = subprocess.run(
            [sys.executable, "-c", "from django.conf import settings; d=settings.DATABASES['default']; print(d['NAME'], d['USER'], d['HOST'], d['PORT'])"],
            env=environment, capture_output=True, text=True, check=True,
        )
        self.assertEqual(result.stdout.strip(), "mivote_dev_db mivote_dev_user 127.0.0.1 5432")


class DemoCommandSafetyTests(TestCase):
    def test_command_rejects_non_dev_settings_before_database_access(self):
        with patch("apps.accounts.management.commands.create_demo_user.validate_dev_target", side_effect=ImproperlyConfigured("bloqueado")):
            with patch("apps.accounts.management.commands.create_demo_user.getpass") as prompt:
                with self.assertRaises(ImproperlyConfigured):
                    call_command("create_demo_user", verbosity=0)
                prompt.assert_not_called()

    def test_command_creates_common_user_and_is_idempotent(self):
        from allauth.account.models import EmailAddress
        from django.contrib.auth import get_user_model
        from apps.tenants.models import Membership, Tenant

        with patch("apps.accounts.management.commands.create_demo_user.validate_dev_target"):
            with patch("apps.accounts.management.commands.create_demo_user.getpass", side_effect=["safe-demo-password-123", "safe-demo-password-123"]) as prompt:
                call_command("create_demo_user", verbosity=0)
                call_command("create_demo_user", verbosity=0)
                self.assertEqual(prompt.call_count, 2)
        user = get_user_model().objects.get(email="demo@mivote.invalid")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(EmailAddress.objects.filter(user=user, verified=True).exists())
        tenant = Tenant.objects.get(personal_owner=user)
        self.assertEqual(tenant.plan.code, "free")
        self.assertEqual(Membership.objects.get(tenant=tenant, user=user).role, Membership.Role.OWNER)
        self.assertEqual(Tenant.objects.filter(personal_owner=user).count(), 1)
