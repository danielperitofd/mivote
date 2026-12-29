"""Offline Stripe Sandbox settings contracts; no service or database connection."""
import os
import subprocess
import sys
from unittest.mock import Mock

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.stripe_sandbox_safety import EXPECTED, validate_stripe_sandbox_connection


SANDBOX = {
    "PATH": os.environ.get("PATH", ""),
    "DJANGO_SETTINGS_MODULE": "config.settings.stripe_sandbox",
    "MIVOTE_STRIPE_SANDBOX_CONFIRM_ISOLATED": "1",
    "MIVOTE_STRIPE_SANDBOX_HOST": "stripe-sandbox.example.invalid",
    "MIVOTE_STRIPE_SANDBOX_DJANGO_SECRET_KEY": "fictional-sandbox-only-secret-long-enough",
    "MIVOTE_STRIPE_SANDBOX_DB_PASSWORD": "fictional-sandbox-db-password",
    "MIVOTE_STRIPE_SANDBOX_REDIS_URL": "redis://:fictional-sandbox-password@127.0.0.1:6383/0",
    "MIVOTE_STRIPE_SANDBOX_STRIPE_SECRET_KEY": "sk_test_fictional_only",
    "MIVOTE_STRIPE_SANDBOX_WEBHOOK_SECRET": "whsec_fictional_only",
    "MIVOTE_STRIPE_SANDBOX_PORTAL_CONFIGURATION_ID": "bpc_fictional_only",
    "POSTGRES_DB": "mivote_dev_db", "POSTGRES_USER": "mivote_dev_user",
    "DJANGO_ALLOWED_HOSTS": "mivote-dev.miroutepe.com.br",
}

CHECK = (
    "from django.conf import settings as s; d=s.DATABASES['default']; "
    "assert (d['NAME'],d['USER'],d['HOST'],d['PORT']) == "
    "('mivote_stripe_sandbox_db','mivote_stripe_sandbox_user','127.0.0.1','5432'); "
    "assert s.ALLOWED_HOSTS == ['stripe-sandbox.example.invalid']; "
    "assert s.CSRF_TRUSTED_ORIGINS == ['https://stripe-sandbox.example.invalid']; "
    "assert s.SECURE_SSL_REDIRECT and s.SESSION_COOKIE_SECURE and s.CSRF_COOKIE_SECURE; "
    "assert s.SESSION_COOKIE_NAME == 'mivote_stripe_sandbox_sessionid'; "
    "assert s.CSRF_COOKIE_NAME == 'mivote_stripe_sandbox_csrftoken'; "
    "assert s.STATIC_ROOT.name == '.stripe-sandbox-staticfiles'; "
    "assert s.CHANNEL_LAYERS['default']['CONFIG']['prefix'] == 'mivote:stripe-sandbox:channels'; "
    "assert s.CACHES['default']['KEY_PREFIX'] == 'mivote:stripe-sandbox:cache'; "
    "assert s.MIVOTE_PRESENCE_NAMESPACE == 'mivote:stripe-sandbox:presence'; "
    "assert s.MIVOTE_STRIPE_ENABLED and s.MIVOTE_STRIPE_ENVIRONMENT == 'test'; "
    "assert s.MIVOTE_STRIPE_SECRET_KEY.startswith('sk_test_') and not s.MIVOTE_STRIPE_PIX_ENABLED; "
    "assert not s.MIVOTE_PRESENTER_SIGNUP_OPEN and not s.MIVOTE_GOOGLE_LOGIN_ENABLED"
)


class StripeSandboxSettingsTests(SimpleTestCase):
    def load(self, changes=None, removed=()):
        environ = {**SANDBOX, **(changes or {})}
        for key in removed:
            environ.pop(key, None)
        return subprocess.run([sys.executable, "-c", CHECK], env=environ,
                              capture_output=True, text=True, timeout=10)

    def test_isolated_destinations_and_https(self):
        result = self.load()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_required_dedicated_values_fail_closed(self):
        for key in ("MIVOTE_STRIPE_SANDBOX_CONFIRM_ISOLATED", "MIVOTE_STRIPE_SANDBOX_HOST",
                    "MIVOTE_STRIPE_SANDBOX_DJANGO_SECRET_KEY", "MIVOTE_STRIPE_SANDBOX_DB_PASSWORD",
                    "MIVOTE_STRIPE_SANDBOX_REDIS_URL", "MIVOTE_STRIPE_SANDBOX_STRIPE_SECRET_KEY",
                    "MIVOTE_STRIPE_SANDBOX_WEBHOOK_SECRET", "MIVOTE_STRIPE_SANDBOX_PORTAL_CONFIGURATION_ID"):
            with self.subTest(key=key):
                self.assertNotEqual(self.load(removed=(key,)).returncode, 0)

    def test_live_pix_and_cross_environment_destinations_rejected(self):
        cases = (
            {"MIVOTE_STRIPE_SANDBOX_STRIPE_SECRET_KEY": "sk_live_fictional_only"},
            {"MIVOTE_STRIPE_ENVIRONMENT": "live"},
            {"MIVOTE_STRIPE_SECRET_KEY": "sk_live_fictional_only"},
            {"STRIPE_API_KEY": "sk_live_fictional_only"},
            {"MIVOTE_STRIPE_PIX_ENABLED": "1"},
            {"MIVOTE_STRIPE_SANDBOX_HOST": "mivote-dev.miroutepe.com.br"},
            {"MIVOTE_STRIPE_SANDBOX_HOST": "mivote-ceo.miroutepe.com.br"},
            {"MIVOTE_STRIPE_SANDBOX_HOST": "mivote.miroutepe.com.br"},
            {"MIVOTE_STRIPE_SANDBOX_REDIS_URL": "redis://:fictional@127.0.0.1:6382/0"},
            {"MIVOTE_STRIPE_SANDBOX_REDIS_URL": "redis://:fictional@127.0.0.1:6381/0"},
            {"MIVOTE_STRIPE_SANDBOX_REDIS_URL": "redis://:fictional@other.example.invalid:6383/0"},
        )
        for case in cases:
            with self.subTest(case=tuple(case)):
                self.assertNotEqual(self.load(case).returncode, 0)

    def test_database_identity_guard(self):
        database = {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": EXPECTED[0],
                                "USER": EXPECTED[1], "HOST": EXPECTED[2], "PORT": "5432",
                                "PASSWORD": "fictional"}}
        cursor = Mock()
        cursor.fetchone.return_value = EXPECTED
        connection = Mock()
        connection.cursor.return_value.__enter__ = Mock(return_value=cursor)
        connection.cursor.return_value.__exit__ = Mock(return_value=False)
        validate_stripe_sandbox_connection("config.settings.stripe_sandbox", database, connection)
        for name in ("mivote_dev_db", "mivote_demo_db", "mivote_prod_db", "mivote_test_db"):
            with self.subTest(name=name), self.assertRaises(ImproperlyConfigured):
                validate_stripe_sandbox_connection("config.settings.stripe_sandbox",
                    {"default": {**database["default"], "NAME": name}}, connection)
        cursor.fetchone.return_value = ("mivote_dev_db", *EXPECTED[1:])
        with self.assertRaises(ImproperlyConfigured):
            validate_stripe_sandbox_connection("config.settings.stripe_sandbox", database, connection)
