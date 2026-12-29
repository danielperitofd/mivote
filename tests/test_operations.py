from datetime import timedelta
from io import StringIO
from contextlib import redirect_stdout, redirect_stderr
import importlib.util
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.core.models import OperationalHeartbeat
from apps.core.health import operational_snapshot
from apps.core.observability import SafeJsonFormatter
import json
import logging
import subprocess
from pathlib import Path


class HealthTests(TestCase):
    def test_liveness_is_public_and_non_disclosing(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertEqual(response["Cache-Control"], "no-store")

    @patch("apps.core.health.redis_probe", return_value=True)
    def test_readiness_requires_fresh_success_and_reports_only_status(self, redis_probe):
        self.assertEqual(self.client.get(reverse("readiness")).status_code, 503)
        OperationalHeartbeat.objects.create(name="deadlines", last_success_at=timezone.now())
        response = self.client.get(reverse("readiness"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ready"})
        self.assertEqual(response["Cache-Control"], "no-store")
        heartbeat = OperationalHeartbeat.objects.get(name="deadlines")
        heartbeat.last_success_at = timezone.now() - timedelta(minutes=2)
        heartbeat.save()
        self.assertEqual(self.client.get(reverse("readiness")).status_code, 503)

    @patch("apps.core.health.redis_probe", return_value=False)
    def test_redis_failure_and_database_failure_do_not_disclose_details(self, redis_probe):
        response = self.client.get(reverse("readiness"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})
        with patch("apps.core.health.database_probe", return_value=False):
            self.assertEqual(self.client.get(reverse("readiness")).json(), {"status": "unavailable"})

    def test_details_require_superuser_and_contain_only_aggregates(self):
        path = reverse("operational_details")
        self.assertEqual(self.client.get(path).status_code, 302)
        ordinary = get_user_model().objects.create_user("ops-user@example.test", "safe-password")
        self.client.force_login(ordinary)
        self.assertEqual(self.client.get(path).status_code, 403)
        staff = get_user_model().objects.create_superuser("ops-admin@example.test", "safe-password")
        self.client.force_login(staff)
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        self.assertIn("pending_deadlines", response.json())
        self.assertNotIn("password", response.content.decode().lower())
        self.assertEqual(response["Cache-Control"], "no-store")

    @patch("apps.core.health.redis_probe", return_value=True)
    def test_failure_after_last_success_blocks_readiness(self, redis_probe):
        OperationalHeartbeat.objects.create(name="deadlines", last_success_at=timezone.now() - timedelta(seconds=4), last_failure_at=timezone.now())
        self.assertFalse(operational_snapshot()["ready"])

    def test_worker_heartbeat_success_and_failure(self):
        call_command("process_live_deadlines", stdout=StringIO())
        heartbeat = OperationalHeartbeat.objects.get(name="deadlines")
        self.assertIsNotNone(heartbeat.last_success_at)
        self.assertEqual(heartbeat.failed_count, 0)
        with patch("apps.live_sessions.management.commands.process_live_deadlines.due_deadlines", side_effect=RuntimeError("internal")):
            with self.assertRaises(CommandError):
                call_command("process_live_deadlines", stdout=StringIO())
        heartbeat.refresh_from_db()
        self.assertIsNotNone(heartbeat.last_failure_at)

    def test_structured_log_omits_message_and_sensitive_extra(self):
        record = logging.makeLogRecord({"levelno": logging.ERROR, "levelname": "ERROR", "msg": "password=private",
                                        "event": "http_error", "status": 403, "route": "live_action", "token": "secret"})
        payload = json.loads(SafeJsonFormatter().format(record))
        self.assertEqual(payload["route"], "live_action")
        self.assertNotIn("password", str(payload))
        self.assertNotIn("secret", str(payload))

    def test_deploy_plan_is_safe_and_rejects_unknown_release(self):
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("deploy_demo_plan", root / "scripts" / "deploy_demo.py")
        deploy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(deploy)
        with tempfile.TemporaryDirectory() as directory:
            checkout = Path(directory)
            def git(*args):
                return subprocess.run(["git", *args], cwd=checkout, check=True,
                                      capture_output=True, text=True).stdout.strip()
            git("init", "-q")
            git("config", "user.name", "MiVote Test")
            git("config", "user.email", "test@example.invalid")
            git("branch", "-M", deploy.BRANCH)
            (checkout / "tracked.txt").write_text("fictional")
            git("add", "tracked.txt")
            git("commit", "-qm", "test")
            sha = git("rev-parse", "HEAD")
            output = StringIO()
            with patch.object(deploy, "DEV", checkout), redirect_stdout(output):
                self.assertEqual(deploy.main(["--release", sha, "--plan"]), 0)
                with redirect_stderr(StringIO()):
                    self.assertEqual(deploy.main(["--release", "0" * 40, "--plan"]), 1)
            self.assertIn("nenhuma alteração executada", output.getvalue())
