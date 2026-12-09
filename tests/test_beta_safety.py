from io import StringIO
import os
import subprocess
import sys
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.adapters import MiVoteAccountAdapter, MiVoteSocialAccountAdapter


class BetaSafetyTests(TestCase):
    def test_beta_settings_require_independent_secrets_and_closed_signup(self):
        env = {
            "PATH": os.environ.get("PATH", ""),
            "DJANGO_SETTINGS_MODULE": "config.settings.beta",
            "MIVOTE_BETA_SECRET_KEY": "test-only-unique-beta-secret-12345678901234567890",
            "MIVOTE_BETA_DB_PASSWORD": "test-only-db-password",
            "MIVOTE_BETA_REDIS_URL": "redis://:test-only-redis-password@127.0.0.1:6381/0",
            "MIVOTE_BETA_EMAIL_HOST": "smtp.example.invalid",
            "MIVOTE_BETA_EMAIL_PORT": "587",
            "MIVOTE_BETA_EMAIL_USER": "beta@example.invalid",
            "MIVOTE_BETA_EMAIL_PASSWORD": "test-only-email-password",
            "MIVOTE_BETA_FROM_EMAIL": "beta@example.invalid",
        }
        code = "from django.conf import settings; assert settings.DEBUG is False; assert settings.MIVOTE_PRESENTER_SIGNUP_OPEN is False; assert settings.DATABASES['default']['NAME'] == 'mivote_beta_db'; assert settings.SESSION_COOKIE_SECURE; assert settings.CACHES['default']['KEY_PREFIX'] == 'mivote:beta:cache'"
        result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        env.pop("MIVOTE_BETA_SECRET_KEY")
        result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)

    @override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=False)
    def test_private_beta_closes_local_and_social_signup(self):
        self.assertFalse(MiVoteAccountAdapter().is_open_for_signup(None))
        self.assertFalse(MiVoteSocialAccountAdapter().is_open_for_signup(None, None))

    @override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=False, MIVOTE_GOOGLE_LOGIN_ENABLED=False)
    def test_beta_public_pages_keep_participant_entry_without_signup_cta(self):
        landing = self.client.get(reverse("landing"))
        self.assertContains(landing, "Acesso para convidados")
        self.assertContains(landing, 'href="/participar/"')
        self.assertNotContains(landing, "Começar gratuitamente")
        login = self.client.get(reverse("account_login"))
        self.assertContains(login, "Beta privada")
        self.assertNotContains(login, "Continuar com Google")

    @override_settings(MIVOTE_PRESENTER_SIGNUP_OPEN=False)
    def test_public_presenter_signup_cannot_create_account(self):
        before = get_user_model().objects.count()
        self.client.post(reverse("account_signup"), {
            "email": "uninvited@example.test", "password1": "long-safe-demo-password-123",
            "password2": "long-safe-demo-password-123",
        })
        self.assertEqual(get_user_model().objects.count(), before)

    def test_invite_command_rejects_test_settings_before_database_or_prompt(self):
        with patch("apps.accounts.management.commands.invite_beta_presenter.getpass") as prompt:
            with self.assertRaises(CommandError):
                call_command("invite_beta_presenter", email="invited@example.test", stdout=StringIO())
            prompt.assert_not_called()
