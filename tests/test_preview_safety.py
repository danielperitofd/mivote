import os
import subprocess
import sys
from unittest.mock import Mock, patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from config.preview_access import CeoHomeMiddleware, PreviewAccessMiddleware, PreviewWebSocketAccess, valid_access
from config.preview_safety import EXPECTED, validate_preview_connection


PREVIEW = {
    "PATH": os.environ.get("PATH", ""),
    "DJANGO_SETTINGS_MODULE": "config.settings.preview",
    "MIVOTE_PREVIEW_SECRET_KEY": "preview-only-test-secret-long-enough-123456789",
    "MIVOTE_PREVIEW_DB_PASSWORD": "test-only-db-password",
    "MIVOTE_PREVIEW_REDIS_URL": "redis://:test-only-redis-password@127.0.0.1:6382/0",
    "MIVOTE_PREVIEW_ACCESS_ISSUER": "https://example.cloudflareaccess.com",
    "MIVOTE_PREVIEW_ACCESS_AUD_DEV": "dev-audience-test",
    "MIVOTE_PREVIEW_ACCESS_AUD_CEO": "ceo-audience-test",
    "MIVOTE_PREVIEW_ACCESS_EMAIL": "owner@example.invalid",
    "POSTGRES_DB": "mivote_prod_db", "POSTGRES_USER": "prod_user",
    "MIVOTE_STRIPE_ENABLED": "1", "MIVOTE_STRIPE_PIX_ENABLED": "1",
}


class PreviewSettingsTests(SimpleTestCase):
    def test_settings_are_private_and_fixed_to_dev(self):
        code = ("from django.conf import settings; d=settings.DATABASES['default']; "
                "assert (d['NAME'],d['USER'],d['HOST'],d['PORT']) == "
                "('mivote_dev_db','mivote_dev_user','127.0.0.1','5432'); "
                "assert not settings.DEBUG and settings.SESSION_COOKIE_SECURE and settings.CSRF_COOKIE_SECURE; "
                "assert settings.SECURE_SSL_REDIRECT and not settings.MIVOTE_STRIPE_ENABLED; "
                "assert not settings.MIVOTE_STRIPE_PIX_ENABLED and not settings.MIVOTE_PRESENTER_SIGNUP_OPEN; "
                "assert not settings.MIVOTE_GOOGLE_LOGIN_ENABLED; "
                "assert settings.ALLOWED_HOSTS == ['mivote-dev.miroutepe.com.br','mivote-ceo.miroutepe.com.br']")
        result = subprocess.run([sys.executable, "-c", code], env=PREVIEW,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        for key in ("MIVOTE_PREVIEW_SECRET_KEY", "MIVOTE_PREVIEW_DB_PASSWORD",
                    "MIVOTE_PREVIEW_REDIS_URL", "MIVOTE_PREVIEW_ACCESS_AUD_CEO"):
            result = subprocess.run([sys.executable, "-c", code],
                                    env={k: v for k, v in PREVIEW.items() if k != key},
                                    capture_output=True, text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)

    def test_database_identity_rejects_other_targets(self):
        valid = {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": EXPECTED[0],
                             "USER": EXPECTED[1], "HOST": EXPECTED[2], "PORT": "5432", "PASSWORD": "placeholder"}}
        cursor = Mock()
        cursor.fetchone.return_value = EXPECTED
        connection = Mock()
        connection.cursor.return_value.__enter__ = Mock(return_value=cursor)
        connection.cursor.return_value.__exit__ = Mock(return_value=False)
        validate_preview_connection("config.settings.preview", valid, connection)
        for name in ("mivote_demo_db", "mivote_test_db", "mivote_prod_db"):
            with self.assertRaises(ImproperlyConfigured):
                validate_preview_connection("config.settings.preview", {"default": {**valid["default"], "NAME": name}}, connection)
        cursor.fetchone.return_value = ("mivote_demo_db", *EXPECTED[1:])
        with self.assertRaises(ImproperlyConfigured):
            validate_preview_connection("config.settings.preview", valid, connection)


@override_settings(MIVOTE_PREVIEW_ACCESS_ISSUER="https://example.cloudflareaccess.com",
    MIVOTE_PREVIEW_ACCESS_AUD_DEV="dev-aud", MIVOTE_PREVIEW_ACCESS_AUD_CEO="ceo-aud",
    MIVOTE_PREVIEW_ACCESS_EMAIL="owner@example.invalid")
class PreviewAccessTests(SimpleTestCase):
    def setUp(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def token(self, audience="dev-aud", email="owner@example.invalid"):
        import time
        now = int(time.time())
        return jwt.encode({"iss": "https://example.cloudflareaccess.com", "aud": [audience],
                           "email": email, "iat": now, "exp": now + 300}, self.key,
                          algorithm="RS256", headers={"kid": "preview-test"})

    def test_signature_owner_audience_and_expiry_required(self):
        signer = Mock()
        signer.get_signing_key_from_jwt.return_value.key = self.key.public_key()
        with patch("config.preview_access._keys", return_value=signer):
            self.assertTrue(valid_access(self.token(), "mivote-dev.miroutepe.com.br"))
            self.assertFalse(valid_access(self.token(), "mivote-ceo.miroutepe.com.br"))
            self.assertFalse(valid_access(self.token(email="other@example.invalid"), "mivote-dev.miroutepe.com.br"))
            self.assertFalse(valid_access(self.token(), "other.example.invalid"))
            self.assertFalse(valid_access("garbage", "mivote-dev.miroutepe.com.br"))
            signer.get_signing_key_from_jwt.return_value.key = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()
            self.assertFalse(valid_access(self.token(), "mivote-dev.miroutepe.com.br"))

    def test_http_guard_and_ceo_redirect(self):
        request = Mock()
        request.get_host.return_value = "mivote-ceo.miroutepe.com.br"
        request.path = "/"
        request.META = {}
        called = Mock(return_value=Mock(status_code=200))
        with patch("config.preview_access.valid_access", return_value=False):
            self.assertEqual(PreviewAccessMiddleware(called)(request).status_code, 403)
            called.assert_not_called()
        with patch("config.preview_access.valid_access", return_value=True):
            self.assertEqual(PreviewAccessMiddleware(CeoHomeMiddleware(called))(request).url, "/ceo/")
        request.path = "/ceo/"
        with patch("config.preview_access.valid_access", return_value=True):
            PreviewAccessMiddleware(CeoHomeMiddleware(called))(request)
            called.assert_called_once()

    def test_websocket_guard_denies_missing_token(self):
        import asyncio
        events = []
        async def receive():
            return {"type": "websocket.connect"}
        async def send(message):
            events.append(message)
        async def app(scope, receive, send):
            events.append({"type": "websocket.accept"})
        scope = {"type": "websocket", "headers": [(b"host", b"mivote-dev.miroutepe.com.br")]}
        asyncio.run(PreviewWebSocketAccess(app)(scope, receive, send))
        self.assertEqual(events, [{"type": "websocket.close", "code": 4403}])

    def test_websocket_requires_matching_access_identity(self):
        import asyncio
        from config import preview_access
        events = []
        async def receive():
            return {"type": "websocket.connect"}
        async def send(message):
            events.append(message)
        async def app(scope, receive, send):
            events.append({"type": "websocket.accept"})
        scope = {"type": "websocket", "headers": [(b"host", b"mivote-ceo.miroutepe.com.br"),
               (b"cf-access-jwt-assertion", b"fictional-token")]}
        async def checked(token, host):
            return preview_access.valid_access(token, host)
        def direct_async(fn, **kwargs):
            return checked
        with patch("asgiref.sync.sync_to_async", side_effect=direct_async):
            with patch("config.preview_access.valid_access", return_value=False):
                asyncio.run(PreviewWebSocketAccess(app)(scope, receive, send))
        self.assertEqual(events, [{"type": "websocket.close", "code": 4403}])
        events.clear()
        with patch("asgiref.sync.sync_to_async", side_effect=direct_async):
            with patch("config.preview_access.valid_access", return_value=True) as validate:
                asyncio.run(PreviewWebSocketAccess(app)(scope, receive, send))
        validate.assert_called_once_with("fictional-token", "mivote-ceo.miroutepe.com.br")
        self.assertEqual(events, [{"type": "websocket.accept"}])
