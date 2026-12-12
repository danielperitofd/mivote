#!/usr/bin/env python3
"""Guarded DEMO deployment. Run as mivote-demo only; privileged actions use a fixed helper."""
import argparse
from datetime import datetime, timezone
import fcntl
import pwd
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid

DEV = Path("/var/www/mivote_dev")
DEMO = Path("/var/www/mivote_demo")
BACKUPS = Path("/var/lib/mivote-demo/backups")
ADMIN = Path("/usr/local/libexec/mivote-demo-admin")
ENV_FILE = Path("/etc/mivote-demo/demo.env")
BRANCH = "mivote-3.0-django"
SHA = re.compile(r"[0-9a-f]{40}\Z")
HOST = "mivote.miroutepe.com.br"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


class DeploymentError(Exception):
    pass


def base_env():
    return {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "HOME": pwd.getpwuid(os.geteuid()).pw_dir, "LANG": "C.UTF-8"}


def run(args, *, cwd=DEMO, env=None, capture=False):
    result = subprocess.run(args, cwd=cwd, env=base_env() if env is None else env,
                            text=True, capture_output=True, timeout=900)
    if result.returncode:
        raise DeploymentError(f"Etapa falhou: {args[0]} (código {result.returncode}); verificar logs locais protegidos.")
    return result.stdout.strip() if capture else ""


def demo_env():
    if ENV_FILE.is_symlink() or not ENV_FILE.is_file() or ENV_FILE.stat().st_mode & 0o077 or ENV_FILE.stat().st_uid not in (0, os.getuid()):
        raise DeploymentError("Arquivo de ambiente ausente, symlink ou permissões excessivas")
    result = base_env()
    allowed = {"DJANGO_SETTINGS_MODULE", "MIVOTE_DEMO_SECRET_KEY", "MIVOTE_DEMO_DB_PASSWORD",
               "MIVOTE_DEMO_REDIS_URL", "MIVOTE_DEMO_RESTORE_DB_PASSWORD"}
    seen = set()
    for raw in ENV_FILE.read_text().splitlines():
        if not raw or raw.startswith("#"):
            continue
        key, separator, value = raw.partition("=")
        if not separator or key not in allowed or key in seen or "\x00" in value or "\r" in value:
            raise DeploymentError("Formato inválido do arquivo de ambiente")
        seen.add(key)
        result[key] = value  # Literal bytes after '='; no shell expansion or quote stripping.
    if result.get("DJANGO_SETTINGS_MODULE") != "config.settings.demo":
        raise DeploymentError("Settings DEMO obrigatórias")
    return result


def http_status(url, timeout=3):
    request = urllib.request.Request(url, headers={"Host": HOST, "X-Forwarded-Proto": "https"})
    try:
        with PROXY.open(request, timeout=timeout) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def static_manifest(directory):
    entries = list(directory.rglob("*"))
    files = sorted(path for path in entries if path.is_file())
    if not files or any(path.is_symlink() for path in entries):
        raise DeploymentError("Backup estático vazio ou contém symlink")
    return {str(path.relative_to(directory)): sha256(path) for path in files}


def migration_plan_pending(output):
    if not output.isdecimal():
        raise DeploymentError("Plano de migrations inválido")
    return int(output) > 0


class System:
    def __init__(self, release):
        self.release = release
        self.env = None
        self.old = None
        self.backup = None
        self.migrations = False
        self.maintenance = False
        self.schema_started = False
        self.state = {name: False for name in (
            "backup_started", "backup_verified", "dependencies_prepared", "code_changed",
            "db_touched", "static_published", "services_restarted", "validated")}
        self.log_path = None

    def log(self, event):
        if self.log_path:
            with self.log_path.open("a") as stream:
                os.chmod(self.log_path, 0o600)
                stream.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(), "event": event,
                                         "release": self.release}) + "\n")

    def git(self, *args, cwd=DEMO):
        return run(["git", *args], cwd=cwd, capture=True)

    def validate(self):
        if pwd.getpwuid(os.geteuid()).pw_name != "mivote-demo" or os.geteuid() == 0:
            raise DeploymentError("Aplicação exige usuário de serviço mivote-demo, nunca root")
        if DEMO.is_symlink() or DEMO.resolve() != DEMO or not (DEMO / ".git").is_dir():
            raise DeploymentError("Checkout DEMO inesperado")
        if DEMO.stat().st_uid != os.getuid() or (DEMO.stat().st_mode & 0o022):
            raise DeploymentError("Checkout DEMO com proprietário ou permissões inseguros")
        if self.git("branch", "--show-current") != BRANCH or self.git("status", "--porcelain", "--untracked-files=all"):
            raise DeploymentError("Branch inesperada ou checkout alterado")
        self.old = self.git("rev-parse", "HEAD")
        if not SHA.fullmatch(self.old):
            raise DeploymentError("HEAD inválido")
        if not (DEMO / ".venv/bin/python").is_file():
            raise DeploymentError("Ambiente virtual DEMO ausente")
        if not BACKUPS.is_dir() or BACKUPS.is_symlink() or BACKUPS.stat().st_mode & 0o077 or BACKUPS.stat().st_uid != os.getuid():
            raise DeploymentError("Diretório de backup protegido ausente")
        if not ADMIN.is_file() or ADMIN.is_symlink() or ADMIN.stat().st_uid != 0 or ADMIN.stat().st_mode & 0o022:
            raise DeploymentError("Helper administrativo não instalado com proteção adequada")
        if ADMIN.parent.stat().st_uid != 0 or ADMIN.parent.stat().st_mode & 0o022:
            raise DeploymentError("Diretório do helper não está protegido")
        self.env = demo_env()

    def lock(self):
        if pwd.getpwuid(os.geteuid()).pw_name != "mivote-demo" or os.geteuid() == 0 or DEMO.is_symlink() or (DEMO / ".git").is_symlink() or not (DEMO / ".git").is_dir():
            raise DeploymentError("Contexto DEMO inválido antes do lock")
        path = DEMO / ".git/deploy.lock"
        if path.is_symlink():
            raise DeploymentError("Lock inesperado")
        handle = path.open("a+")
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            handle.close()
            raise DeploymentError("Outra implantação está em andamento") from exc
        return handle

    def preflight(self):
        run(["bash", str(DEV / "scripts/demo-preflight.sh")], env=self.env)

    def revalidate_checkout(self):
        if self.git("branch", "--show-current") != BRANCH or self.git("status", "--porcelain", "--untracked-files=all"):
            raise DeploymentError("Checkout alterado após lock")
        if self.git("rev-parse", "HEAD") != self.old:
            raise DeploymentError("HEAD mudou após lock")

    def transfer(self):
        if DEV.is_symlink() or not DEV.is_dir():
            raise DeploymentError("Origem DEV inesperada")
        if self.git("branch", "--show-current", cwd=DEV) != BRANCH:
            raise DeploymentError("Branch DEV inesperada")
        if self.git("cat-file", "-t", self.release, cwd=DEV) != "commit":
            raise DeploymentError("Release não é commit")
        run(["git", "merge-base", "--is-ancestor", self.release, BRANCH], cwd=DEV)
        self.git("fetch", "--no-tags", str(DEV), self.release)
        if self.git("rev-parse", self.release) != self.release:
            raise DeploymentError("SHA transferido não corresponde")
        run(["git", "merge-base", "--is-ancestor", self.old, self.release])
        changed = self.git("diff", "--name-only", self.old, self.release).splitlines()
        self.requirements = "requirements.txt" in changed
        if self.requirements:
            raise DeploymentError("Alteração de requirements bloqueada até ativação isolada do venv homologada")
        self.catalog_required = any(name.startswith("apps/billing/") for name in changed)

    def admin(self, action):
        run(["sudo", "-n", str(ADMIN), action])

    def enter(self):
        self.admin("enter")
        self.maintenance = True
        if http_status("http://127.0.0.1:8084/") != 503:
            raise DeploymentError("Proxy não confirmou manutenção HTTP 503")
        self.admin("quiesce")
        self.admin("assert-quiesced")
        self.log("maintenance_and_writers_stopped")

    def backup_data(self):
        self.admin("assert-quiesced")
        self.state["backup_started"] = True
        self.backup = BACKUPS / f"release-{self.old[:12]}-{int(time.time())}"
        self.backup.mkdir(mode=0o700)
        self.log_path = self.backup / "operations.jsonl"
        self.log("backup_started")
        dbfile = self.backup / "database.dump"
        env = {**self.env, "PGPASSWORD": self.env["MIVOTE_DEMO_DB_PASSWORD"]}
        run(["pg_dump", "-Fc", "--no-owner", "--no-acl", "-h", "127.0.0.1", "-p", "5432",
             "-U", "mivote_demo_user", "-f", str(dbfile), "mivote_demo_db"], env=env)
        run(["pg_restore", "--list", str(dbfile)], env=env, capture=True)
        static = DEMO / "staticfiles"
        if not static.is_dir() or static.is_symlink():
            raise DeploymentError("Staticfiles ausente ou inválido")
        original_manifest = static_manifest(static)
        shutil.copytree(static, self.backup / "staticfiles", symlinks=False)
        if original_manifest != static_manifest(self.backup / "staticfiles"):
            raise DeploymentError("Cópia de estáticos não corresponde à origem")
        (self.backup / "manifest.json").write_text(json.dumps({"old": self.old, "target": self.release,
            "database_sha256": sha256(dbfile), "static_manifest": original_manifest}) + "\n")
        self.state["backup_verified"] = True
        self.log("backup_verified")
        print(f"Backup verificado: {self.backup} (SHA256 {sha256(dbfile)})")

    def prepare_candidate(self):
        self.admin("assert-quiesced")
        self.stage = tempfile.TemporaryDirectory(prefix="mivote-release-")
        archive = subprocess.Popen(["git", "archive", self.release], cwd=DEMO, env=base_env(), stdout=subprocess.PIPE)
        extract = subprocess.run(["tar", "-x", "-C", self.stage.name], env=base_env(), stdin=archive.stdout, timeout=60)
        archive.stdout.close()
        if extract.returncode or archive.wait(timeout=60):
            raise DeploymentError("Extração do release falhou")
        code = ("import django; django.setup(); from django.db import connection; "
                "from django.db.migrations.executor import MigrationExecutor; "
                "e=MigrationExecutor(connection); print(len(e.migration_plan(e.loader.graph.leaf_nodes())))")
        result = run([str(DEMO / ".venv/bin/python"), "-c", code], cwd=Path(self.stage.name),
                     env={**self.env, "DJANGO_SETTINGS_MODULE": "config.settings.demo"}, capture=True)
        self.migrations = migration_plan_pending(result)
        self.log("migration_plan_checked")

    def isolated_restore(self):
        if not self.migrations:
            return
        self.admin("assert-quiesced")
        password = self.env.get("MIVOTE_DEMO_RESTORE_DB_PASSWORD", "")
        if not password or password.startswith("REPLACE_WITH_"):
            raise DeploymentError("Credencial da role descartável ausente")
        env = {**self.env, "PGPASSWORD": password, "MIVOTE_DEMO_RESTORE_TEST": "1"}
        self.admin("restore-create")
        try:
            identity = run(["psql", "-X", "-At", "-h", "127.0.0.1", "-p", "5432", "-U", "mivote_demo_restore_user",
                            "-d", "mivote_demo_restore_test", "-c", "SELECT current_database() || ':' || current_user"],
                           env=env, capture=True)
            if identity != "mivote_demo_restore_test:mivote_demo_restore_user":
                raise DeploymentError("Identidade da restauração inválida")
            forbidden = subprocess.run(["psql", "-X", "-At", "-h", "127.0.0.1", "-p", "5432", "-U", "mivote_demo_restore_user",
                                        "-d", "mivote_demo_db", "-c", "SELECT 1"], env=env, cwd=DEMO,
                                       capture_output=True, timeout=5)
            if forbidden.returncode == 0:
                raise DeploymentError("Role descartável possui acesso ao banco DEMO")
            run(["pg_restore", "--exit-on-error", "--no-owner", "--no-acl", "-h", "127.0.0.1", "-p", "5432",
                 "-U", "mivote_demo_restore_user", "-d", "mivote_demo_restore_test", str(self.backup / "database.dump")], env=env)
            run([str(DEMO / ".venv/bin/python"), "manage.py", "migrate", "--noinput",
                 "--settings=config.settings.demo_restore"], cwd=Path(self.stage.name), env=env)
            self.log("isolated_restore_verified")
        finally:
            self.admin("restore-drop")

    def install_dependencies(self):
        if self.requirements:
            raise DeploymentError("Alteração de requirements bloqueada")
        self.state["dependencies_prepared"] = True

    def merge(self):
        self.admin("assert-quiesced")
        self.state["code_changed"] = True
        self.git("merge", "--ff-only", self.release)
        run([str(DEMO / ".venv/bin/python"), "manage.py", "check", "--deploy", "--settings=config.settings.demo"], env=self.env)
        run([str(DEMO / ".venv/bin/python"), "manage.py", "migrate", "--plan", "--settings=config.settings.demo"], env=self.env)

    def migrate(self):
        if not self.migrations:
            return
        self.admin("assert-quiesced")
        self.schema_started = True
        self.state["db_touched"] = True
        self.log("database_change_started")
        run([str(DEMO / ".venv/bin/python"), "manage.py", "migrate", "--noinput", "--settings=config.settings.demo"], env=self.env)

    def catalog(self):
        if not self.catalog_required:
            return
        self.admin("assert-quiesced")
        self.state["db_touched"] = True
        self.log("catalog_change_started")
        run([str(DEMO / ".venv/bin/python"), "manage.py", "init_plans", "--settings=config.settings.demo"], env=self.env)

    def collectstatic(self):
        self.admin("assert-quiesced")
        self.state["static_published"] = True
        run([str(DEMO / ".venv/bin/python"), "manage.py", "collectstatic", "--noinput", "--settings=config.settings.demo"], env=self.env)

    def restart_and_check(self):
        self.admin("restart")
        self.state["services_restarted"] = True
        url = "http://127.0.0.1:8083"
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            try:
                if http_status(url + "/health/ready/", timeout=min(2, max(0.1, deadline - time.monotonic()))) == 200:
                    break
            except (urllib.error.URLError, TimeoutError):
                pass
            time.sleep(min(2, max(0, deadline - time.monotonic())))
        else:
            raise DeploymentError("Readiness não ficou saudável após 90 s")
        for path in ("/health/", "/"):
            if http_status(url + path) != 200:
                raise DeploymentError(f"HTTP inesperado em {path}")
        if not (DEMO / "staticfiles/css/application.css").is_file():
            raise DeploymentError("CSS estático essencial ausente")

    def success(self):
        self.admin("exit")
        self.maintenance = False
        try:
            if http_status("http://127.0.0.1:8084/static/css/application.css") != 200:
                raise DeploymentError("CSS não servido corretamente pelo proxy")
            record = self.backup / "deployed.json"
            temporary = self.backup / "deployed.json.tmp"
            temporary.write_text(json.dumps({"release": self.release, "old": self.old,
                "backup": str(self.backup), "verified_at": int(time.time())}) + "\n")
            temporary.replace(record)
            self.log("release_validated")
            self.state["validated"] = True
        except Exception:
            self.admin("enter")
            self.maintenance = True
            raise
        print(f"Release {self.release} implantado; backup em {self.backup}")

    def failure(self, reason):
        print(f"Falha: {reason}", file=sys.stderr)
        try:
            self.log("deployment_failed")
        except OSError:
            pass
        if self.maintenance and self.state["backup_verified"] and not self.state["db_touched"] and (
                self.state["code_changed"] or self.state["static_published"]):
            try:
                manifest = json.loads((self.backup / "manifest.json").read_text())
                if manifest["old"] != self.old or static_manifest(self.backup / "staticfiles") != manifest["static_manifest"]:
                    raise DeploymentError("Backup de estáticos inválido")
                restored = None
                if self.state["static_published"]:
                    restored = DEMO / f".static-restore-{uuid.uuid4().hex}"
                    shutil.copytree(self.backup / "staticfiles", restored, symlinks=False)
                    if static_manifest(restored) != manifest["static_manifest"]:
                        raise DeploymentError("Cópia de recuperação inválida")
                if self.state["code_changed"] and self.git("rev-parse", "HEAD") != self.old:
                    self.git("reset", "--hard", self.old)
                if self.state["static_published"]:
                    static = DEMO / "staticfiles"
                    if static.is_symlink() or not static.is_dir():
                        raise DeploymentError("Estáticos atuais inesperados")
                    failed = DEMO / f"staticfiles.failed-{uuid.uuid4().hex}"
                    static.rename(failed)
                    restored.rename(static)
                    print(f"Estáticos falhos preservados em {failed}", file=sys.stderr)
                self.admin("restart")
                self.log("code_static_rollback_completed")
                print("Código/estáticos anteriores recuperados; manutenção mantida até revisão de saúde.", file=sys.stderr)
            except Exception:
                print("Rollback de código/estáticos falhou; manutenção mantida.", file=sys.stderr)
        elif self.state["db_touched"]:
            print("Banco potencialmente alterado e preservado; manutenção mantida para decisão manual.", file=sys.stderr)
        print(f"Evidências e backup: {self.backup or 'nenhum backup concluído'}", file=sys.stderr)


def apply(system):
    with system.lock():
        stage = "validate"
        try:
            system.validate()
            system.revalidate_checkout()
            stage = "preflight"
            system.preflight()
            stage = "transfer"
            system.transfer()
            system.revalidate_checkout()
            if system.release == system.old:
                print("Release já instalado")
                return
            stage = "maintenance"
            system.enter()
            stage = "backup"
            system.backup_data()
            stage = "dependencies"
            system.install_dependencies()
            stage = "candidate_plan"
            system.prepare_candidate()
            stage = "isolated_restore"
            system.isolated_restore()
            stage = "merge"
            system.merge()
            stage = "migration"
            system.migrate()
            stage = "catalog"
            system.catalog()
            stage = "collectstatic"
            system.collectstatic()
            stage = "health"
            system.restart_and_check()
            stage = "publish"
            system.success()
        except Exception as exc:
            system.failure(f"{stage}:{type(exc).__name__}")
            raise
        finally:
            if hasattr(system, "stage"):
                system.stage.cleanup()


def main(argv=None):
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--release", required=True)
    args = parser.parse_args(argv)
    if not SHA.fullmatch(args.release):
        parser.error("--release exige SHA completo de 40 caracteres")
    try:
        if args.plan:
            if run(["git", "branch", "--show-current"], cwd=DEV, capture=True) != BRANCH:
                raise DeploymentError("Branch DEV inesperada")
            if run(["git", "cat-file", "-t", args.release], cwd=DEV, capture=True) != "commit":
                raise DeploymentError("Release não é commit")
            run(["git", "merge-base", "--is-ancestor", args.release, BRANCH], cwd=DEV)
            print(f"Plano para {args.release} (nenhuma alteração executada): validar, lock, preflight, transferir, manutenção, backup, restauração isolada se migrations, fast-forward, dependências, migrations, catálogo, estáticos, reinício, health/readiness e registro.")
            return 0
        answer = input(f"Digite o SHA completo {args.release} para autorizar a DEMO: ").strip()
        if answer != args.release:
            raise DeploymentError("Confirmação divergente")
        apply(System(args.release))
        return 0
    except (DeploymentError, OSError, EOFError, subprocess.SubprocessError) as exc:
        print(f"Implantação não concluída: {type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
