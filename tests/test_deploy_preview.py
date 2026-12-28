"""Offline contract tests: no real database, network or systemd access."""
from contextlib import nullcontext
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from django.test import SimpleTestCase


SPEC = importlib.util.spec_from_file_location("deploy_preview", Path(__file__).resolve().parents[1] / "scripts/deploy_preview.py")
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class PreviewDeployTests(SimpleTestCase):
    def test_git_paths_use_nul_for_newline_names_and_detect_ignored_collision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def git(*args):
                return subprocess.run(["git", *args], cwd=root, text=True, capture_output=True, check=True).stdout.strip()
            git("init", "-q")
            git("config", "user.name", "Preview Test")
            git("config", "user.email", "preview@example.invalid")
            git("branch", "-M", module.BRANCH)
            (root / ".gitignore").write_text("*.txt\n")
            git("add", ".gitignore")
            git("commit", "-qm", "old")
            old = git("rev-parse", "HEAD")
            name = "ignored\nfile.txt"
            (root / name).write_text("local")
            git("add", "-f", name)
            git("commit", "-qm", "new")
            new = git("rev-parse", "HEAD")
            git("restore", "--source", old, "--staged", "--worktree", "--", ".")
            git("update-ref", f"refs/heads/{module.BRANCH}", old, new)
            (root / name).write_text("private")
            deployment = module.Deployment(new)
            deployment.old = old
            with patch.object(module, "ROOT", root), patch.object(module, "REMOTE", new):
                self.assertIn(name, module.git_paths("ls-tree", "-r", "--name-only", "-z", new))
                with self.assertRaisesRegex(module.DeployError, "sobrescreveria"):
                    deployment.verify_target()

    def test_merge_failure_requires_clean_head_and_no_pending_operation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def git(*args):
                return subprocess.run(["git", *args], cwd=root, text=True, capture_output=True, check=True).stdout.strip()
            git("init", "-q")
            git("config", "user.name", "Preview Test")
            git("config", "user.email", "preview@example.invalid")
            git("branch", "-M", module.BRANCH)
            (root / "app.txt").write_text("old")
            git("add", ".")
            git("commit", "-qm", "old")
            old = git("rev-parse", "HEAD")
            with patch.object(module, "ROOT", root):
                module.assert_git_state(old)
                (root / "app.txt").write_text("partial")
                with self.assertRaises(module.DeployError):
                    module.assert_git_state(old)
                git("restore", "--", "app.txt")
                (root / ".git" / "MERGE_HEAD").write_text(old)
                with self.assertRaisesRegex(module.DeployError, "pendente"):
                    module.assert_git_state(old)

    def test_record_fsync_after_replace_blocks_automatic_rollback(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            old, new = "b" * 40, "a" * 40
            with patch.object(module, "STATE", state), patch.object(module, "RELEASE_RECORD", state / "deployed-release.json"):
                module.write_release_record(old, "bootstrap")
                deployment = module.Deployment(new)
                deployment.old = old
                deployment.lock = lambda: nullcontext()
                for name in ("check_context", "verify_active_release", "load_environment", "verify_target",
                             "preflight", "stop_writers", "backup_data", "update", "start_services", "validate"):
                    setattr(deployment, name, lambda: None)
                rollback = []
                deployment.rollback = lambda: rollback.append(True)
                original_fsync = module.os.fsync
                def fail_directory(fd):
                    if module.os.fstat(fd).st_mode & 0o170000 == 0o040000:
                        raise OSError("directory fsync failed")
                    return original_fsync(fd)
                with patch.object(module.os, "fsync", side_effect=fail_directory), patch.object(module, "command", return_value=""):
                    with self.assertRaisesRegex(module.DeployError, "publicado ou divergente"):
                        deployment.apply()
                self.assertEqual(module.read_release_record(), new)
                self.assertEqual(rollback, [])

    def test_failed_emergency_stop_is_reported_as_unconfirmed(self):
        deployment = module.Deployment("a" * 40)
        with patch.object(module, "command", side_effect=module.DeployError("stop failed")), \
             patch.object(module, "assert_writers_stopped", side_effect=module.DeployError("active")):
            with self.assertRaisesRegex(module.DeployError, "Parada não confirmada"):
                deployment.stop_after_failed_validation("readiness failed", module.DeployError("failed"))

    def test_interrupted_merge_with_dirty_index_never_restarts(self):
        deployment = module.Deployment("a" * 40)
        deployment.old = "b" * 40
        deployment.lock = lambda: nullcontext()
        for name in ("check_context", "verify_active_release", "load_environment", "verify_target",
                     "preflight", "stop_writers", "backup_data"):
            setattr(deployment, name, lambda: None)
        def interrupted_update():
            deployment.update_started = True
            raise module.DeployError("merge interrupted")
        deployment.update = interrupted_update
        starts = []
        deployment.start_services = lambda: starts.append(True)
        with patch.object(module, "command", return_value=""), patch.object(module, "git", return_value=deployment.old), \
             patch.object(module, "assert_git_state", side_effect=module.DeployError("index dirty")):
            with self.assertRaisesRegex(module.DeployError, "Estado Git após merge não verificável"):
                deployment.apply()
        self.assertEqual(starts, [])

    def test_record_failure_before_replace_allows_old_release_rollback(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            old, new = "b" * 40, "a" * 40
            with patch.object(module, "STATE", state), patch.object(module, "RELEASE_RECORD", state / "deployed-release.json"):
                module.write_release_record(old, "bootstrap")
                deployment = module.Deployment(new)
                deployment.old = old
                deployment.lock = lambda: nullcontext()
                for name in ("check_context", "verify_active_release", "load_environment", "verify_target",
                             "preflight", "stop_writers", "backup_data", "start_services", "validate"):
                    setattr(deployment, name, lambda: None)
                def updated():
                    deployment.update_started = deployment.code_changed = deployment.backup_valid = True
                deployment.update = updated
                rollback = []
                deployment.rollback = lambda: rollback.append(True)
                with patch.object(module, "command", return_value=""), patch.object(module, "git", return_value=new), \
                     patch.object(module, "assert_git_state"), patch.object(module.os, "replace", side_effect=OSError("replace failed")):
                    with self.assertRaises(OSError):
                        deployment.apply()
                self.assertEqual(module.read_release_record(), old)
                self.assertEqual(rollback, [True])

    def test_plan_is_read_only_and_apply_requires_full_sha(self):
        with patch.object(module.Deployment, "check_context") as context, \
             patch.object(module.Deployment, "apply") as apply, patch.object(module, "git", return_value="a" * 40):
            self.assertEqual(module.main(["--plan"]), 0)
            context.assert_called_once()
            apply.assert_not_called()
        with self.assertRaises(module.DeployError):
            module.Deployment("1234").verify_target()

    def test_environment_file_discovered_without_fixed_setup_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / ".preview-local"
            state.mkdir(mode=0o700)
            setup = state / "setup.random"
            setup.mkdir(mode=0o700)
            env = setup / "preview.env"
            env.write_text("DJANGO_SETTINGS_MODULE=config.settings.preview\n"
                "MIVOTE_PREVIEW_SECRET_KEY='fictional key with spaces'\n"
                "MIVOTE_PREVIEW_DB_PASSWORD=fake-db\n"
                "MIVOTE_PREVIEW_REDIS_URL=redis://:fake@127.0.0.1:6382/0\n"
                "MIVOTE_PREVIEW_ACCESS_ISSUER=https://example.cloudflareaccess.com\n"
                "MIVOTE_PREVIEW_ACCESS_AUD_DEV=dev\nMIVOTE_PREVIEW_ACCESS_AUD_CEO=ceo\n"
                "MIVOTE_PREVIEW_ACCESS_EMAIL=owner@example.invalid\n")
            env.chmod(0o600)
            with patch.object(module, "STATE", state):
                found = module.env_path_from_unit(f"[Service]\nEnvironmentFile={env}\n")
                self.assertEqual(found, env)
                self.assertEqual(module.read_env(found)["MIVOTE_PREVIEW_SECRET_KEY"], "fictional key with spaces")
                with self.assertRaises(module.DeployError):
                    module.env_path_from_unit("[Service]\nEnvironmentFile=/etc/mivote-demo/demo.env\n")

    def test_migration_or_requirement_change_blocks_target(self):
        deployment = module.Deployment("a" * 40)
        deployment.old = "b" * 40
        def git(*args):
            if args[0] == "cat-file":
                return "commit"
            return "apps/billing/migrations/0008_new.py\nrequirements.txt"
        with patch.object(module, "git", side_effect=git), patch.object(module, "git_paths", return_value={"apps/billing/migrations/0008_new.py", "requirements.txt"}), patch.object(module, "command"):
            with self.assertRaisesRegex(module.DeployError, "Dependências ou migrations"):
                deployment.verify_target()

    def test_stop_order_and_no_active_writer_before_backup(self):
        deployment = module.Deployment("a" * 40)
        calls = []
        with patch.object(module, "command", side_effect=lambda args, **kwargs: calls.append(args) or ""), \
             patch.object(module, "assert_writers_stopped"):
            deployment.stop_writers()
        self.assertEqual([item[-1] for item in calls], list(module.UNITS))
        self.assertTrue(deployment.services_stopped)

    def test_second_deployment_cannot_acquire_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / ".preview-local"
            state.mkdir()
            with patch.object(module, "STATE", state):
                first = module.Deployment("a" * 40).lock()
                try:
                    with self.assertRaisesRegex(module.DeployError, "Outra atualização"):
                        module.Deployment("b" * 40).lock()
                finally:
                    first.close()

    def test_preflight_checks_effective_migration_plan_and_jwt_block(self):
        deployment = module.Deployment("a" * 40)
        deployment.env = {"DJANGO_SETTINGS_MODULE": "config.settings.preview"}
        calls = []
        with patch.object(module, "command", side_effect=lambda args, **kwargs: calls.append(args) or ""), \
             patch.object(module, "unit_active", return_value=True), patch.object(module, "probe", return_value=403):
            deployment.preflight()
        self.assertTrue(any(args[:3] == [str(module.ROOT / ".venv/bin/python"), "manage.py", "migrate"] for args in calls))

    def test_failed_dump_does_not_touch_current_static(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / ".preview-local"
            state.mkdir()
            static = root / ".preview-staticfiles"
            static.mkdir()
            (static / "app.css").write_text("existing")
            deployment = module.Deployment("a" * 40)
            deployment.old = "b" * 40
            deployment.env = {"MIVOTE_PREVIEW_DB_PASSWORD": "fictional"}
            with patch.object(module, "STATE", state), patch.object(module, "STATIC", static), \
                 patch.object(module, "command", side_effect=module.DeployError("pg_dump failed")):
                with self.assertRaises(module.DeployError):
                    deployment.backup_data()
                self.assertFalse(deployment.backup_valid)
                deployment.rollback()
            self.assertEqual((static / "app.css").read_text(), "existing")

    def test_pipeline_failure_before_code_change_restores_old_services_only(self):
        deployment = module.Deployment("a" * 40)
        order = []
        deployment.lock = lambda: nullcontext()
        for name in ("check_context", "load_environment", "verify_target", "preflight", "stop_writers", "start_services", "validate"):
            setattr(deployment, name, lambda n=name: order.append(n))
        deployment.services_stopped = True
        deployment.verify_active_release = lambda: None
        deployment.backup_data = lambda: (_ for _ in ()).throw(module.DeployError("dump failed"))
        with patch.object(module, "command", return_value=""):
            with self.assertRaises(module.DeployError):
                deployment.apply()
        self.assertEqual(order[-2:], ["start_services", "validate"])
        self.assertFalse(deployment.code_changed)

    def test_pipeline_success_sequence_is_exclusive_to_preview(self):
        deployment = module.Deployment("a" * 40)
        deployment.old = "b" * 40
        deployment.backup = Path("/tmp/fictional-preview-backup")
        deployment.lock = lambda: nullcontext()
        deployment.verify_active_release = lambda: order.append("verify_active_release")
        order = []
        for name in ("check_context", "load_environment", "verify_target", "preflight",
                     "stop_writers", "backup_data", "update", "start_services", "validate"):
            setattr(deployment, name, lambda n=name: order.append(n))
        with patch.object(module, "command", return_value=""), patch.object(module, "write_release_record") as record:
            deployment.apply()
        self.assertEqual(order, ["check_context", "check_context", "verify_active_release", "load_environment", "verify_target",
            "preflight", "stop_writers", "backup_data", "update", "start_services", "validate"])
        record.assert_called_once_with("a" * 40, "deploy")

    def test_backup_manifest_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "app.css").write_text("ok")
            (root / "link").symlink_to(root / "app.css")
            with self.assertRaises(module.DeployError):
                module.manifest(root)

    def test_rollback_restores_verified_static_and_code_without_database_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            static = root / ".preview-staticfiles"
            static.mkdir()
            (static / "app.css").write_text("new")
            backup = root / "backup"
            saved = backup / "staticfiles"
            saved.mkdir(parents=True)
            (saved / "app.css").write_text("old")
            (backup / "manifest.json").write_text(json.dumps({"static_manifest": module.manifest(saved)}))
            deployment = module.Deployment("a" * 40)
            deployment.old = "b" * 40
            deployment.backup = backup
            deployment.backup_valid = deployment.code_changed = deployment.static_changed = True
            calls = []
            with patch.object(module, "ROOT", root), patch.object(module, "STATIC", static), \
                 patch.object(module, "command", side_effect=lambda args, **kwargs: calls.append(args) or ""), \
                 patch.object(module, "assert_writers_stopped"), patch.object(module, "assert_git_state"):
                deployment.rollback()
            self.assertEqual((static / "app.css").read_text(), "old")
            self.assertTrue(any(args[:2] == ["git", "restore"] for args in calls))
            self.assertTrue(any(args[:2] == ["git", "update-ref"] for args in calls))
            self.assertFalse(any(args[0] in {"psql", "pg_restore"} for args in calls))

    def test_git_rollback_keeps_ignored_preview_state(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def git(*args):
                result = subprocess.run(["git", *args], cwd=root, text=True, capture_output=True, check=True)
                return result.stdout.strip()
            git("init", "-q")
            git("config", "user.name", "Preview Test")
            git("config", "user.email", "preview@example.invalid")
            git("branch", "-M", module.BRANCH)
            (root / ".gitignore").write_text(".preview-local/\n")
            (root / "app.txt").write_text("old")
            git("add", ".")
            git("commit", "-qm", "old")
            old = git("rev-parse", "HEAD")
            state = root / ".preview-local"
            state.mkdir()
            (state / "preview.env").write_text("fictional only")
            (root / "app.txt").write_text("new")
            (root / "new.txt").write_text("new file")
            git("add", ".")
            git("commit", "-qm", "new")
            new = git("rev-parse", "HEAD")
            git("restore", "--source", old, "--staged", "--worktree", "--", ".")
            git("update-ref", f"refs/heads/{module.BRANCH}", old, new)
            self.assertEqual(git("status", "--porcelain", "--untracked-files=all"), "")
            self.assertEqual((root / "app.txt").read_text(), "old")
            self.assertFalse((root / "new.txt").exists())
            self.assertEqual((state / "preview.env").read_text(), "fictional only")

    def test_release_record_atomic_and_head_divergence_blocks_apply(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            with patch.object(module, "STATE", state), patch.object(module, "RELEASE_RECORD", state / "deployed-release.json"):
                module.write_release_record("a" * 40, "bootstrap")
                self.assertEqual(module.read_release_record(), "a" * 40)
                self.assertEqual(list(state.glob(".deployed-release-*")), [])
                deployment = module.Deployment("c" * 40)
                deployment.old = "b" * 40
                with self.assertRaisesRegex(module.DeployError, "HEAD difere"):
                    deployment.verify_active_release()
                self.assertEqual(module.read_release_record(), "a" * 40)

    def test_bootstrap_requires_explicit_attestation_and_never_overwrites(self):
        with patch.object(module.Deployment, "check_context"), patch.object(module.Deployment, "bootstrap") as bootstrap:
            self.assertEqual(module.main(["--bootstrap", "a" * 40]), 1)
            bootstrap.assert_not_called()
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            (state / "deployed-release.json").write_text("existing")
            deployment = module.Deployment("a" * 40)
            deployment.lock = lambda: nullcontext()
            deployment.check_context = lambda: None
            with patch.object(module, "STATE", state), patch.object(module, "RELEASE_RECORD", state / "deployed-release.json"):
                with self.assertRaisesRegex(module.DeployError, "já existe"):
                    deployment.bootstrap()

    def test_rollback_refuses_restore_when_stop_or_state_confirmation_fails(self):
        deployment = module.Deployment("a" * 40)
        deployment.old = "b" * 40
        deployment.backup_valid = deployment.code_changed = deployment.static_changed = True
        calls = []
        def fake_command(args, **kwargs):
            calls.append(args)
            if args[-1] == module.UNITS[1]:
                raise module.DeployError("stop failed")
            return ""
        with patch.object(module, "command", side_effect=fake_command):
            with self.assertRaises(module.DeployError):
                deployment.rollback()
        self.assertFalse(any(args[0] == "git" for args in calls))
        with patch.object(module, "command", return_value=""), \
             patch.object(module, "assert_writers_stopped", side_effect=module.DeployError("active")):
            with self.assertRaises(module.DeployError):
                deployment.rollback()

    def test_fresh_heartbeat_and_service_activity_are_required(self):
        deployment = module.Deployment("a" * 40)
        deployment.restart_started_at = module.datetime.now(module.timezone.utc)
        deployment.env = {"DJANGO_SETTINGS_MODULE": "config.settings.preview"}
        calls = []
        def fake_command(args, **kwargs):
            calls.append(args)
            return ""
        with patch.object(module, "command", side_effect=fake_command), \
             patch.object(module, "unit_active", return_value=True), \
             patch.object(module, "probe", return_value=403):
            deployment.validate()
        self.assertIn("last_deadline_success_at", calls[-1][-1])
        self.assertIn(deployment.restart_started_at.isoformat(), calls[-1][-1])
        with patch.object(module, "unit_active", return_value=False), \
             patch.object(module.time, "monotonic", side_effect=[0, 91]):
            with self.assertRaises(module.DeployError):
                deployment.validate()

    def test_ignored_path_collision_and_private_target_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "ignored.txt").write_text("private")
            deployment = module.Deployment("a" * 40)
            deployment.old = "b" * 40
            def fake_git(*args):
                if args[0] == "cat-file":
                    return "commit"
                if args[0] == "ls-tree":
                    return "ignored.txt" if args[-1] == deployment.release else ""
                return ""
            with patch.object(module, "ROOT", root), patch.object(module, "git", side_effect=fake_git), \
                 patch.object(module, "git_paths", side_effect=lambda *args: {"ignored.txt"} if args[0] == "ls-tree" and args[-1] == deployment.release else set()), \
                 patch.object(module, "command", return_value=""):
                with self.assertRaisesRegex(module.DeployError, "sobrescreveria"):
                    deployment.verify_target()
            with patch.object(module, "git", side_effect=lambda *args: "commit" if args[0] == "cat-file" else ""), \
                 patch.object(module, "git_paths", return_value={"config/settings/preview.py"}), \
                 patch.object(module, "command", return_value=""):
                with self.assertRaisesRegex(module.DeployError, "configuração operacional"):
                    deployment.verify_target()

    def test_interruption_after_code_change_rolls_back_before_restart(self):
        deployment = module.Deployment("a" * 40)
        deployment.old = "b" * 40
        deployment.lock = lambda: nullcontext()
        deployment.check_context = lambda: None
        deployment.verify_active_release = lambda: None
        deployment.load_environment = lambda: None
        deployment.verify_target = lambda: None
        deployment.preflight = lambda: None
        deployment.stop_writers = lambda: None
        deployment.backup_data = lambda: setattr(deployment, "backup_valid", True)
        deployment.update = lambda: (setattr(deployment, "code_changed", True),
                                     (_ for _ in ()).throw(KeyboardInterrupt()))
        events = []
        deployment.rollback = lambda: events.append("rollback")
        deployment.start_services = lambda: events.append("restart")
        deployment.validate = lambda: events.append("validate")
        with patch.object(module, "command", return_value=""), patch.object(module, "git", return_value="a" * 40), patch.object(module, "assert_git_state"):
            with self.assertRaises(KeyboardInterrupt):
                deployment.apply()
        self.assertEqual(events, ["rollback", "restart", "validate"])

    def test_partial_failure_preserves_release_record(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            with patch.object(module, "STATE", state), patch.object(module, "RELEASE_RECORD", state / "deployed-release.json"):
                module.write_release_record("b" * 40, "bootstrap")
                deployment = module.Deployment("a" * 40)
                deployment.old = "b" * 40
                deployment.lock = lambda: nullcontext()
                deployment.check_context = lambda: None
                deployment.verify_active_release = lambda: None
                deployment.load_environment = lambda: None
                deployment.verify_target = lambda: None
                deployment.preflight = lambda: None
                deployment.stop_writers = lambda: None
                deployment.backup_data = lambda: setattr(deployment, "backup_valid", True)
                deployment.update = lambda: setattr(deployment, "code_changed", True)
                deployment.start_services = lambda: None
                deployment.validate = lambda: (_ for _ in ()).throw(module.DeployError("readiness failed"))
                deployment.rollback = lambda: None
                with patch.object(module, "command", return_value=""):
                    with self.assertRaises(module.DeployError):
                        deployment.apply()
                self.assertEqual(module.read_release_record(), "b" * 40)
