"""Only simulations and temporary directories; no DEMO or persistent DB access."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location("deploy_demo", Path(__file__).resolve().parents[1] / "scripts/deploy_demo.py")
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


class FakeLock:
    def __enter__(self): return self
    def __exit__(self, *_): return False


class FakeStage:
    def cleanup(self): pass


class FakeSystem:
    def __init__(self, fail=None, migrations=False, catalog=False):
        self.release, self.old = "b" * 40, "a" * 40
        self.fail, self.migrations, self.catalog_required = fail, migrations, catalog
        self.maintenance = False
        self.state = {key: False for key in ("backup_started", "backup_verified", "dependencies_prepared",
            "code_changed", "db_touched", "static_published", "services_restarted", "validated")}
        self.calls = []
        self.stage = FakeStage()

    def step(self, name):
        self.calls.append(name)
        if name == self.fail:
            raise deploy.DeploymentError(name)

    def lock(self):
        self.step("lock")
        return FakeLock()
    def validate(self): self.step("validate")
    def revalidate_checkout(self): self.step("revalidate")
    def preflight(self): self.step("preflight")
    def transfer(self): self.step("transfer")
    def enter(self):
        self.step("proxy_503")
        self.step("writers_stopped")
        self.maintenance = True
    def backup_data(self):
        self.state["backup_started"] = True
        self.step("pg_dump")
        self.step("copy_static")
        self.state["backup_verified"] = True
    def install_dependencies(self):
        self.step("dependencies")
        self.state["dependencies_prepared"] = True
    def prepare_candidate(self): self.step("migration_plan")
    def isolated_restore(self):
        if self.migrations: self.step("restore")
    def merge(self):
        self.state["code_changed"] = True
        self.step("merge")
    def migrate(self):
        if self.migrations:
            self.state["db_touched"] = True
            self.step("migrate")
    def catalog(self):
        if self.catalog_required:
            self.state["db_touched"] = True
            self.step("catalog")
    def collectstatic(self):
        self.state["static_published"] = True
        self.step("collectstatic")
    def restart_and_check(self):
        self.state["services_restarted"] = True
        self.step("restart")
        self.step("readiness")
    def success(self):
        self.step("success")
        self.state["validated"] = True
        self.maintenance = False
    def failure(self, reason):
        self.calls.append("failure")
        if self.state["db_touched"]:
            self.calls.append("preserve_db")
        elif self.state["backup_verified"] and (self.state["code_changed"] or self.state["static_published"]):
            self.calls.append("rollback_code_static")
        else:
            self.calls.append("no_destructive_rollback")


class DeploySimulationTests(unittest.TestCase):
    def test_success_and_writers_stopped_before_backup_and_migrations(self):
        fake = FakeSystem(migrations=True)
        deploy.apply(fake)
        self.assertLess(fake.calls.index("proxy_503"), fake.calls.index("writers_stopped"))
        self.assertLess(fake.calls.index("writers_stopped"), fake.calls.index("pg_dump"))
        self.assertLess(fake.calls.index("writers_stopped"), fake.calls.index("migrate"))
        self.assertTrue(fake.state["validated"])

    def test_backup_failure_and_partial_backup_never_trigger_destructive_rollback(self):
        for point in ("pg_dump", "copy_static"):
            fake = FakeSystem(fail=point)
            with self.assertRaises(deploy.DeploymentError): deploy.apply(fake)
            self.assertIn("no_destructive_rollback", fake.calls)
            self.assertTrue(fake.maintenance)

    def test_dependencies_and_restore_fail_before_code_change(self):
        for point in ("dependencies", "restore"):
            fake = FakeSystem(fail=point, migrations=point == "restore")
            with self.assertRaises(deploy.DeploymentError): deploy.apply(fake)
            self.assertIn("no_destructive_rollback", fake.calls)
            self.assertFalse(fake.state["code_changed"])

    def test_changed_requirements_block_before_maintenance_or_venv_write(self):
        system = deploy.System("b" * 40)
        system.old = "a" * 40
        def git(*args, **kwargs):
            if args[0] == "branch": return deploy.BRANCH
            if args[0] == "cat-file": return "commit"
            if args[0] == "rev-parse": return "b" * 40
            if args[0] == "diff": return "requirements.txt"
            return ""
        system.git = git
        with patch.object(deploy, "run", return_value="") as command:
            with self.assertRaises(deploy.DeploymentError): system.transfer()
        self.assertEqual(command.call_count, 2)
        self.assertFalse(system.state["dependencies_prepared"])

    def test_migration_and_catalog_failures_preserve_database(self):
        for point, migrations, catalog in (("migrate", True, False), ("catalog", False, True)):
            fake = FakeSystem(fail=point, migrations=migrations, catalog=catalog)
            with self.assertRaises(deploy.DeploymentError): deploy.apply(fake)
            self.assertIn("preserve_db", fake.calls)

    def test_static_and_readiness_failures_before_database_writes_allow_code_rollback(self):
        for point in ("collectstatic", "readiness"):
            fake = FakeSystem(fail=point)
            with self.assertRaises(deploy.DeploymentError): deploy.apply(fake)
            self.assertIn("rollback_code_static", fake.calls)

    def test_readiness_failure_after_migration_keeps_maintenance_and_db(self):
        fake = FakeSystem(fail="readiness", migrations=True)
        with self.assertRaises(deploy.DeploymentError): deploy.apply(fake)
        self.assertIn("preserve_db", fake.calls)
        self.assertTrue(fake.maintenance)

    def test_dirty_checkout_and_simultaneous_lock_stop_before_writes(self):
        for point in ("lock", "validate", "revalidate"):
            fake = FakeSystem(fail=point)
            with self.assertRaises(deploy.DeploymentError): deploy.apply(fake)
            self.assertNotIn("proxy_503", fake.calls)

    def test_actual_lock_rejects_second_process_without_demo_access(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".git").mkdir()
            with patch.object(deploy, "DEMO", root), patch.object(deploy.pwd, "getpwuid", return_value=type("User", (), {"pw_name": "mivote-demo"})()), patch.object(deploy.os, "geteuid", return_value=1000):
                first = deploy.System("b" * 40).lock()
                try:
                    with self.assertRaises(deploy.DeploymentError): deploy.System("b" * 40).lock()
                finally:
                    first.close()

    def test_pending_migration_is_based_on_database_plan(self):
        self.assertTrue(deploy.migration_plan_pending("1"))
        self.assertFalse(deploy.migration_plan_pending("0"))
        with self.assertRaises(deploy.DeploymentError): deploy.migration_plan_pending("No planned migration operations")

    def test_maintenance_requires_real_503_before_writers_stop(self):
        system = deploy.System("b" * 40)
        actions = []
        system.admin = lambda action: actions.append(action)
        with patch.object(deploy, "http_status", return_value=200):
            with self.assertRaises(deploy.DeploymentError): system.enter()
        self.assertEqual(actions, ["enter"])
        self.assertTrue(system.maintenance)
        actions.clear()
        with patch.object(deploy, "http_status", return_value=503):
            system.enter()
        self.assertEqual(actions, ["enter", "quiesce", "assert-quiesced"])

    def test_literal_env_preserves_special_characters(self):
        with tempfile.TemporaryDirectory() as temp:
            env_file = Path(temp) / "demo.env"
            env_file.write_text('DJANGO_SETTINGS_MODULE=config.settings.demo\nMIVOTE_DEMO_DB_PASSWORD= espaço "aspas" \\ barra / e $literal\n')
            env_file.chmod(0o600)
            with patch.object(deploy, "ENV_FILE", env_file):
                env = deploy.demo_env()
            self.assertEqual(env["MIVOTE_DEMO_DB_PASSWORD"], ' espaço "aspas" \\ barra / e $literal')

    def test_restore_settings_use_disposable_db_and_local_memory_only(self):
        root = Path(__file__).resolve().parents[1]
        environment = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(root),
            "MIVOTE_DEMO_RESTORE_TEST": "1", "MIVOTE_DEMO_RESTORE_DB_PASSWORD": "fake-restore",
            "MIVOTE_DEMO_SECRET_KEY": "fake-only-secret", "MIVOTE_DEMO_DB_PASSWORD": "fake-demo",
            "MIVOTE_DEMO_REDIS_URL": "redis://:fake@127.0.0.1:6381/0"}
        code = ("import json; from config.settings import demo_restore as s; "
                "print(json.dumps([s.DATABASES['default']['NAME'], s.DATABASES['default']['USER'], "
                "s.MIVOTE_PRESENCE_REDIS_URL, s.CACHES['default']['BACKEND']]))")
        result = subprocess.run([sys.executable, "-c", code], cwd=root, env=environment,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), ["mivote_demo_restore_test", "mivote_demo_restore_user", "",
                                                     "django.core.cache.backends.locmem.LocMemCache"])

    def test_preexisting_restore_database_cannot_be_dropped_by_pipeline(self):
        system = deploy.System("b" * 40)
        system.migrations = True
        system.env = {"MIVOTE_DEMO_RESTORE_DB_PASSWORD": "fake"}
        calls = []
        def admin(action):
            calls.append(action)
            if action == "restore-create": raise deploy.DeploymentError("database already exists")
        system.admin = admin
        with self.assertRaises(deploy.DeploymentError): system.isolated_restore()
        self.assertNotIn("restore-drop", calls)

    def test_plan_and_invalid_release_are_side_effect_free(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(deploy, "DEV", Path(temp)), patch.object(deploy, "run", side_effect=[deploy.BRANCH, "commit", ""]) as command:
                self.assertEqual(deploy.main(["--plan", "--release", "a" * 40]), 0)
                self.assertEqual(command.call_count, 3)
            self.assertEqual(list(Path(temp).iterdir()), [])
        with self.assertRaises(SystemExit): deploy.main(["--plan", "--release", "invalid"])

    def test_apply_requires_exact_interactive_confirmation(self):
        with patch("builtins.input", return_value="wrong"), patch.object(deploy, "apply") as apply:
            self.assertEqual(deploy.main(["--apply", "--release", "a" * 40]), 1)
            apply.assert_not_called()

    def test_real_rollback_in_temporary_directories_preserves_failed_static(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            backup = root / "backup"
            (backup / "staticfiles").mkdir(parents=True)
            (backup / "staticfiles/style.css").write_text("old")
            (root / "staticfiles").mkdir()
            (root / "staticfiles/style.css").write_text("new")
            manifest = deploy.static_manifest(backup / "staticfiles")
            (backup / "manifest.json").write_text(json.dumps({"old": "a" * 40, "static_manifest": manifest}))
            system = deploy.System("b" * 40)
            system.old, system.backup, system.maintenance = "a" * 40, backup, True
            system.state["backup_verified"] = True
            system.state["code_changed"] = True
            system.state["static_published"] = True
            calls = []
            def git(*args):
                calls.append(args)
                return "b" * 40 if args[0] == "rev-parse" else ""
            system.git = git
            system.admin = lambda action: calls.append(("admin", action))
            with patch.object(deploy, "DEMO", root):
                system.failure("simulated")
            self.assertEqual((root / "staticfiles/style.css").read_text(), "old")
            self.assertEqual(next(root.glob("staticfiles.failed-*/style.css")).read_text(), "new")
            self.assertIn(("reset", "--hard", "a" * 40), calls)
            self.assertTrue(system.maintenance)

    def test_partial_backup_does_not_touch_current_static(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "staticfiles").mkdir()
            (root / "staticfiles/style.css").write_text("current")
            system = deploy.System("b" * 40)
            system.maintenance, system.backup = True, root / "partial"
            system.state["backup_started"] = True
            with patch.object(deploy, "DEMO", root):
                system.failure("pg_dump")
            self.assertEqual((root / "staticfiles/style.css").read_text(), "current")

    def test_real_backup_failure_keeps_current_static(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "demo/staticfiles").mkdir(parents=True)
            (root / "demo/staticfiles/style.css").write_text("current")
            (root / "backups").mkdir()
            system = deploy.System("b" * 40)
            system.old = "a" * 40
            system.env = {"MIVOTE_DEMO_DB_PASSWORD": "fake"}
            system.maintenance = True
            actions = []
            system.admin = lambda action: actions.append(action)
            with (patch.object(deploy, "DEMO", root / "demo"),
                  patch.object(deploy, "BACKUPS", root / "backups"),
                  patch.object(deploy, "run", side_effect=deploy.DeploymentError("pg_dump failed"))):
                with self.assertRaises(deploy.DeploymentError): system.backup_data()
                system.failure("pg_dump")
            self.assertEqual(actions, ["assert-quiesced"])
            self.assertFalse(system.state["backup_verified"])
            self.assertEqual((root / "demo/staticfiles/style.css").read_text(), "current")

    def test_real_static_copy_failure_keeps_current_static(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "demo/staticfiles").mkdir(parents=True)
            (root / "demo/staticfiles/style.css").write_text("current")
            (root / "backups").mkdir()
            system = deploy.System("b" * 40)
            system.old, system.env, system.maintenance = "a" * 40, {"MIVOTE_DEMO_DB_PASSWORD": "fake"}, True
            system.admin = lambda action: None
            def fake_run(args, **kwargs):
                if args[0] == "pg_dump":
                    Path(args[args.index("-f") + 1]).write_bytes(b"fake dump")
                return ""
            with (patch.object(deploy, "DEMO", root / "demo"),
                  patch.object(deploy, "BACKUPS", root / "backups"),
                  patch.object(deploy, "run", side_effect=fake_run),
                  patch.object(deploy.shutil, "copytree", side_effect=OSError("copy failed"))):
                with self.assertRaises(OSError): system.backup_data()
                system.failure("copy_static")
            self.assertFalse(system.state["backup_verified"])
            self.assertEqual((root / "demo/staticfiles/style.css").read_text(), "current")

    def test_real_migration_asserts_writers_stopped_before_db_flag(self):
        system = deploy.System("b" * 40)
        system.migrations = True
        system.env = {}
        actions = []
        system.admin = lambda action: actions.append(action)
        with patch.object(deploy, "run", return_value=""):
            system.migrate()
        self.assertEqual(actions, ["assert-quiesced"])
        self.assertTrue(system.state["db_touched"])


if __name__ == "__main__": unittest.main()
