import os
import subprocess
import sys
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.test_safety import SafeTestRunner, validate_test_target


class PostgreSQLSettingsSafetyTests(SimpleTestCase):
    def _load_settings(self, name, user, approved="1"):
        env = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONPATH": os.getcwd(),
            "DJANGO_SETTINGS_MODULE": "config.settings.test_postgresql",
            "MIVOTE_TEST_DB_NAME": name,
            "MIVOTE_TEST_DB_USER": user,
            "MIVOTE_TEST_DB_PASSWORD": "test-only-password",
            "MIVOTE_TEST_DB_HOST": "127.0.0.1",
            "MIVOTE_TEST_DB_PORT": "5432",
            "MIVOTE_TEST_DB_APPROVED": approved,
        }
        return subprocess.run(
            [sys.executable, "-c", "from django.conf import settings; print(settings.DATABASES['default']['NAME'])"],
            env=env, capture_output=True, text=True, check=False,
        )

    def test_rejects_production_name(self):
        result = self._load_settings("mivote_db", "mivote_test_user")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ImproperlyConfigured", result.stderr)

    def test_rejects_production_user(self):
        result = self._load_settings("mivote_test_db", "mivote_user")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ImproperlyConfigured", result.stderr)

    def test_accepts_explicit_isolated_name_without_connection(self):
        result = self._load_settings("mivote_test_db", "mivote_test_user")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "mivote_test_db")

    def test_customer_signup_flags_are_deliberately_closed_in_postgresql_settings(self):
        env = {
            "PATH": os.environ.get("PATH", ""), "PYTHONPATH": os.getcwd(),
            "DJANGO_SETTINGS_MODULE": "config.settings.test_postgresql",
            "MIVOTE_TEST_DB_NAME": "mivote_test_db",
            "MIVOTE_TEST_DB_USER": "mivote_test_user",
            "MIVOTE_TEST_DB_PASSWORD": "test-only-password",
            "MIVOTE_TEST_DB_HOST": "127.0.0.1", "MIVOTE_TEST_DB_PORT": "5432",
            "MIVOTE_TEST_DB_APPROVED": "1",
        }
        result = subprocess.run(
            [sys.executable, "-c", "from django.conf import settings; print(settings.MIVOTE_PRESENTER_SIGNUP_OPEN, settings.MIVOTE_GOOGLE_LOGIN_ENABLED)"],
            env=env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "False False")

    def test_requires_explicit_approval(self):
        result = self._load_settings("mivote_test_db", "mivote_test_user", approved="0")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ImproperlyConfigured", result.stderr)

    def test_rejects_wrong_effective_test_name(self):
        database = {"default": {
            "ENGINE": "django.db.backends.postgresql", "NAME": "mivote_test_db",
            "USER": "mivote_test_user", "HOST": "127.0.0.1", "PORT": "5432",
            "TEST": {"NAME": "mivote_db"},
        }}
        with patch.dict(os.environ, {"MIVOTE_TEST_DB_APPROVED": "1"}):
            with self.assertRaises(ImproperlyConfigured):
                validate_test_target("config.settings.test_postgresql", database)

    def test_safe_runner_rejects_before_database_preparation(self):
        runner = SafeTestRunner(verbosity=0)
        with patch("config.test_safety.validate_configured_test_target", side_effect=ImproperlyConfigured):
            with patch("django.test.runner.DiscoverRunner.setup_databases") as setup:
                with self.assertRaises(ImproperlyConfigured):
                    runner.setup_databases()
                setup.assert_not_called()

    def test_manage_py_rejects_production_test_settings_before_django_setup(self):
        env = {"PATH": os.environ.get("PATH", ""), "DJANGO_SETTINGS_MODULE": "config.settings.production"}
        result = subprocess.run(
            [sys.executable, "manage.py", "test", "tests"],
            env=env, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Testes exigem configurações isoladas", result.stderr)

    def test_alternative_django_entrypoint_rejects_unsafe_settings(self):
        env = {
            "PATH": os.environ.get("PATH", ""), "PYTHONPATH": os.getcwd(),
            "DJANGO_SECRET_KEY": "test-only-key", "POSTGRES_DB": "unused",
            "POSTGRES_USER": "unused", "POSTGRES_PASSWORD": "unused",
        }
        result = subprocess.run(
            [sys.executable, "-m", "django", "test", "tests", "--settings=config.settings.development"],
            env=env, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ImproperlyConfigured", result.stderr)

    def test_production_variables_are_not_used_as_fallback(self):
        env = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONPATH": os.getcwd(),
            "DJANGO_SETTINGS_MODULE": "config.settings.test_postgresql",
            "POSTGRES_DB": "mivote_db",
            "POSTGRES_USER": "mivote_user",
            "POSTGRES_PASSWORD": "not-a-real-password",
        }
        result = subprocess.run(
            [sys.executable, "-c", "from django.conf import settings; print(settings.DATABASES['default']['NAME'])"],
            env=env, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("MIVOTE_TEST_DB_NAME", result.stderr)
