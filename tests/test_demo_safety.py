import os
import subprocess
import sys
from unittest.mock import Mock, patch

from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from config.demo_safety import EXPECTED, validate_demo_config, validate_demo_connection


class DemoSettingsSafetyTests(SimpleTestCase):
    def test_demo_settings_are_isolated_and_require_independent_secrets(self):
        env = {
            "PATH": os.environ.get("PATH", ""),
            "DJANGO_SETTINGS_MODULE": "config.settings.demo",
            "MIVOTE_DEMO_SECRET_KEY": "test-only-independent-demo-secret-1234567890123456",
            "MIVOTE_DEMO_DB_PASSWORD": "test-only-demo-db-password",
            "MIVOTE_DEMO_REDIS_URL": "redis://:test-only-demo-redis-password@127.0.0.1:6381/0",
            "POSTGRES_DB": "mivote_prod_db",
            "POSTGRES_USER": "prod_user",
        }
        code = ("from django.conf import settings; d=settings.DATABASES['default']; "
                "assert (d['NAME'],d['USER'],d['HOST'],d['PORT']) == "
                "('mivote_demo_db','mivote_demo_user','127.0.0.1','5432'); "
                "assert not settings.DEBUG and settings.SESSION_COOKIE_SECURE and settings.CSRF_COOKIE_SECURE; "
                "assert settings.ALLOWED_HOSTS == ['mivote.miroutepe.com.br']; "
                "assert not settings.MIVOTE_PRESENTER_SIGNUP_OPEN and not settings.MIVOTE_GOOGLE_LOGIN_ENABLED; "
                "assert settings.CACHES['default']['KEY_PREFIX'] == 'mivote:demo:cache'")
        result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        for missing in ("MIVOTE_DEMO_SECRET_KEY", "MIVOTE_DEMO_DB_PASSWORD", "MIVOTE_DEMO_REDIS_URL"):
            incomplete = {key: value for key, value in env.items() if key != missing}
            result = subprocess.run([sys.executable, "-c", code], env=incomplete, capture_output=True, text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)

    def test_config_and_connection_reject_other_targets(self):
        valid = {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": EXPECTED[0],
                             "USER": EXPECTED[1], "HOST": EXPECTED[2], "PORT": "5432", "PASSWORD": "test-only"}}
        validate_demo_config("config.settings.demo", valid)
        for module, db in (("config.settings.production", valid),
                           ("config.settings.demo", {"default": {**valid["default"], "NAME": "mivote_dev_db"}}),
                           ("config.settings.demo", {"default": {**valid["default"], "HOST": "localhost"}})):
            with self.assertRaises(ImproperlyConfigured):
                validate_demo_config(module, db)
        cursor = Mock()
        cursor.fetchone.return_value = EXPECTED
        connection = Mock()
        connection.cursor.return_value.__enter__ = Mock(return_value=cursor)
        connection.cursor.return_value.__exit__ = Mock(return_value=False)
        validate_demo_connection("config.settings.demo", valid, connection)
        cursor.fetchone.return_value = ("mivote_prod_db", *EXPECTED[1:])
        with self.assertRaises(ImproperlyConfigured):
            validate_demo_connection("config.settings.demo", valid, connection)


class DemoPresenterCommandTests(TestCase):
    def test_rejects_non_demo_settings_before_prompt_or_database(self):
        with patch("apps.accounts.management.commands.create_demo_presenter.getpass") as prompt:
            with patch("apps.accounts.management.commands.create_demo_presenter.connection") as connection:
                with self.assertRaises(ImproperlyConfigured):
                    call_command("create_demo_presenter", verbosity=0)
                prompt.assert_not_called()
                connection.cursor.assert_not_called()

    def test_creates_only_common_fictitious_user_and_is_idempotent(self):
        from allauth.account.models import EmailAddress
        from django.contrib.auth import get_user_model
        from apps.tenants.models import Membership, Tenant

        with patch("apps.accounts.management.commands.create_demo_presenter.validate_demo_connection"):
            with patch("apps.accounts.management.commands.create_demo_presenter.getpass",
                       side_effect=["safe-demo-password-123", "safe-demo-password-123"]) as prompt:
                call_command("create_demo_presenter", verbosity=0)
                call_command("create_demo_presenter", verbosity=0)
                self.assertEqual(prompt.call_count, 2)
        user = get_user_model().objects.get(email="demo@mivote.invalid")
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertTrue(EmailAddress.objects.filter(user=user, email=user.email, verified=True).exists())
        tenant = Tenant.objects.get(personal_owner=user)
        self.assertEqual(tenant.plan.code, "free")
        self.assertEqual(Membership.objects.get(tenant=tenant, user=user).role, Membership.Role.OWNER)
        self.assertEqual(Tenant.objects.filter(personal_owner=user).count(), 1)
