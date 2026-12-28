#!/usr/bin/env python3
"""Guarded user-systemd Preview deployment. Never run as root or for DEMO."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

ROOT = Path("/var/www/mivote_dev")
STATE = ROOT / ".preview-local"
STATIC = ROOT / ".preview-staticfiles"
BRANCH = "mivote-3.0-django"
REMOTE = "refs/remotes/origin/mivote-3.0-django"
SHA = re.compile(r"[0-9a-f]{40}\Z")
REMOTE_URLS = {"git@github.com:danielperitofd/mivote.git",
               "https://github.com/danielperitofd/mivote.git",
               "https://github.com/danielperitofd/mivote"}
UNITS = ("mivote-preview-deadlines.timer", "mivote-preview-deadlines.service",
         "mivote-preview-daphne.service", "mivote-preview-nginx.service")
RELEASE_RECORD = STATE / "deployed-release.json"
PRIVATE_PREFIXES = (".preview-local/", ".preview-staticfiles/", ".dev-local/", ".demo-local/",
                    "deploy/preview/preview.env", "deploy/preview/redis.conf")
CONTROLLED_CONFIG = ("config/settings/preview.py", "config/preview_safety.py",
                     "config/preview_access.py", "scripts/deploy_preview.py",
                     "scripts/deploy-preview.sh")


class DeployError(Exception):
    pass


def command(args, *, env=None, capture=True, timeout=120):
    result = subprocess.run(args, cwd=ROOT, env=env, text=True, capture_output=True,
                            timeout=timeout, check=False)
    if result.returncode:
        raise DeployError(f"Falha na etapa {Path(args[0]).name} (código {result.returncode}).")
    return result.stdout.strip() if capture else ""


def git(*args):
    return command(["git", *args])


def git_paths(*args):
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, timeout=120)
    if result.returncode:
        raise DeployError("Falha ao consultar caminhos Git.")
    if result.stdout and not result.stdout.endswith(b"\0"):
        raise DeployError("Lista de caminhos Git incompleta.")
    return {os.fsdecode(path) for path in result.stdout.split(b"\0") if path}


def assert_git_state(expected):
    if git("branch", "--show-current") != BRANCH or git("rev-parse", "HEAD") != expected:
        raise DeployError("HEAD ou branch indeterminado após merge; recuperação manual obrigatória.")
    for marker in ("MERGE_HEAD", "MERGE_MSG", "CHERRY_PICK_HEAD", "REVERT_HEAD",
                   "REBASE_HEAD", "sequencer", "rebase-apply", "rebase-merge", "BISECT_LOG"):
        path = Path(git("rev-parse", "--git-path", marker))
        if not path.is_absolute():
            path = ROOT / path
        if path.exists() or path.is_symlink():
            raise DeployError("Operação Git pendente; recuperação manual obrigatória.")
    for args in (("diff", "--quiet"), ("diff", "--cached", "--quiet")):
        command(["git", *args])
    if git_paths("status", "--porcelain=v1", "-z", "--untracked-files=all"):
        raise DeployError("Árvore Git não está limpa; recuperação manual obrigatória.")


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def manifest(path):
    if not path.is_dir() or path.is_symlink():
        raise DeployError("Diretório estático ausente ou inesperado.")
    files = sorted(item for item in path.rglob("*") if item.is_file())
    if not files or any(item.is_symlink() for item in path.rglob("*")):
        raise DeployError("Estáticos vazios ou com symlink.")
    return {str(item.relative_to(path)): digest(item) for item in files}


def env_path_from_unit(text):
    candidates = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("EnvironmentFile="):
            value = line.partition("=")[2].strip().lstrip("-")
            if value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            candidates.append(value)
    if len(candidates) != 1:
        raise DeployError("Unidade Daphne exige um único EnvironmentFile explícito.")
    path = Path(candidates[0])
    if (not path.is_absolute() or path.name != "preview.env" or path.is_symlink()
            or path.resolve() != path
            or not path.is_file() or path.stat().st_uid != os.getuid()
            or path.stat().st_mode & 0o077 or not path.is_relative_to(STATE.resolve())):
        raise DeployError("EnvironmentFile fora de .preview-local ou sem proteção adequada.")
    for parent in (path.parent, STATE):
        if parent.is_symlink() or parent.stat().st_uid != os.getuid() or parent.stat().st_mode & 0o022:
            raise DeployError("Diretório pai do EnvironmentFile inseguro.")
    return path


def read_env(path):
    allowed = {"DJANGO_SETTINGS_MODULE", "MIVOTE_PREVIEW_SECRET_KEY", "MIVOTE_PREVIEW_DB_PASSWORD",
               "MIVOTE_PREVIEW_REDIS_URL", "MIVOTE_PREVIEW_ACCESS_ISSUER", "MIVOTE_PREVIEW_ACCESS_AUD_DEV",
               "MIVOTE_PREVIEW_ACCESS_AUD_CEO", "MIVOTE_PREVIEW_ACCESS_EMAIL"}
    result = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(Path.home())}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key) or "\x00" in value:
            raise DeployError("Formato do EnvironmentFile incompatível.")
        if key not in allowed:
            continue  # Never import unrelated settings or credentials into the deploy process.
        if key in result or not value:
            raise DeployError("Configuração Preview duplicada ou vazia.")
        try:
            parsed = shlex.split(value, comments=False, posix=True)
        except ValueError as exc:
            raise DeployError("Aspas inválidas no EnvironmentFile.") from exc
        if len(parsed) != 1:
            raise DeployError("Valor ambíguo no EnvironmentFile.")
        result[key] = parsed[0]
    if result.get("DJANGO_SETTINGS_MODULE") != "config.settings.preview" or allowed - result.keys():
        raise DeployError("Configuração Preview incompleta.")
    return result


def probe(host, path="/"):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, request, fp, code, msg, headers, newurl):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(f"http://127.0.0.1:8097{path}",
        headers={"Host": host, "X-Forwarded-Proto": "https"})
    try:
        with opener.open(request, timeout=2) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code


def unit_active(unit):
    result = subprocess.run(["systemctl", "--user", "is-active", unit], cwd=ROOT,
        env={"PATH": "/usr/bin:/bin", "HOME": str(Path.home()),
             **{key: os.environ[key] for key in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS") if key in os.environ}},
        text=True, capture_output=True, timeout=5)
    if result.returncode not in (0, 3) or result.stdout.strip() not in ("active", "inactive", "failed"):
        raise DeployError(f"Estado da unidade Preview não confirmado: {unit}.")
    return result.returncode == 0 and result.stdout.strip() == "active"


def assert_writers_stopped():
    for unit in UNITS:
        state = command(["systemctl", "--user", "show", unit,
                         "--property=ActiveState,MainPID,ControlPID", "--no-pager"], timeout=5)
        fields = dict(line.split("=", 1) for line in state.splitlines() if "=" in line)
        if fields.get("ActiveState") != "inactive" or fields.get("MainPID") != "0" or fields.get("ControlPID") != "0":
            raise DeployError(f"Parada da unidade Preview não confirmada: {unit}.")


def read_release_record():
    path = RELEASE_RECORD
    if path.is_symlink() or not path.is_file() or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        raise DeployError("Registro do release ativo ausente ou inseguro; bootstrap explícito necessário.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeError) as exc:
        raise DeployError("Registro do release ativo inválido.") from exc
    if data.get("version") != 1 or not SHA.fullmatch(data.get("sha", "")):
        raise DeployError("SHA do release ativo inválido.")
    return data["sha"]


def write_release_record(sha, source):
    if not SHA.fullmatch(sha) or source not in ("bootstrap", "deploy"):
        raise DeployError("Registro do release ativo inválido.")
    path = RELEASE_RECORD
    if path.is_symlink():
        raise DeployError("Registro do release ativo inesperado.")
    if path.exists() and (path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077):
        raise DeployError("Registro do release ativo inseguro.")
    fd, temporary = tempfile.mkstemp(prefix=".deployed-release-", dir=STATE)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump({"version": 1, "sha": sha, "source": source,
                       "validated_at": datetime.now(timezone.utc).isoformat()}, output)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
        directory = os.open(STATE, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class Deployment:
    def __init__(self, release=None):
        self.release = release
        self.old = None
        self.env = None
        self.backup = None
        self.backup_valid = False
        self.code_changed = False
        self.update_started = False
        self.static_changed = False
        self.services_stopped = False
        self.log_file = None
        self.active_release = None
        self.restart_started_at = None

    def log(self, event):
        if self.log_file:
            with self.log_file.open("a", encoding="utf-8") as output:
                output.write(json.dumps({"event": event, "old": self.old, "target": self.release}) + "\n")
            self.log_file.chmod(0o600)

    def check_context(self):
        if os.geteuid() == 0 or ROOT.is_symlink() or not (ROOT / ".git").is_dir():
            raise DeployError("Checkout Preview ou usuário inesperado.")
        if git("branch", "--show-current") != BRANCH or git("status", "--porcelain", "--untracked-files=all"):
            raise DeployError("Checkout deve estar limpo na branch aprovada.")
        if git("remote", "get-url", "origin") not in REMOTE_URLS:
            raise DeployError("Origem GitHub não aprovada.")
        self.old = git("rev-parse", "HEAD")
        if not SHA.fullmatch(self.old):
            raise DeployError("HEAD inválido.")
        assert_git_state(self.old)
        if not (ROOT / ".venv/bin/python").is_file() or not STATE.is_dir() or STATE.is_symlink():
            raise DeployError("Venv ou estado Preview ausente.")

    def lock(self):
        if STATE.is_symlink() or not STATE.is_dir() or STATE.stat().st_uid != os.getuid():
            raise DeployError("Estado Preview inseguro.")
        path = STATE / "deploy.lock"
        if path.is_symlink():
            raise DeployError("Lock inesperado.")
        handle = path.open("a+")
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            handle.close()
            raise DeployError("Outra atualização Preview está em andamento.") from exc
        return handle

    def load_environment(self):
        unit = command(["systemctl", "--user", "cat", "mivote-preview-daphne.service"])
        if not re.search(r"^ExecStart=.*daphne\b.*(?:-b|--bind) 127\.0\.0\.1\b.*(?:-p|--port) 8098\b.*config\.asgi:application", unit, re.M):
            raise DeployError("Daphne Preview não corresponde ao bind loopback 8098 esperado.")
        self.env = read_env(env_path_from_unit(unit))

    def verify_target(self):
        if not SHA.fullmatch(self.release or ""):
            raise DeployError("--apply exige SHA completo de 40 caracteres.")
        if self.release == self.old:
            raise DeployError("Release já implantado; nenhuma atualização necessária.")
        if git("cat-file", "-t", self.release) != "commit":
            raise DeployError("Release não é commit.")
        command(["git", "merge-base", "--is-ancestor", self.release, REMOTE])
        command(["git", "merge-base", "--is-ancestor", self.old, self.release])
        changed = git_paths("diff", "--name-only", "-z", self.old, self.release)
        if any(name == "requirements.txt" or name.startswith("apps/") and "/migrations/" in name
               for name in changed):
            raise DeployError("Dependências ou migrations alteradas: atualização bloqueada.")
        if any(name in CONTROLLED_CONFIG or name.startswith(PRIVATE_PREFIXES)
               or name == ".env" or name.startswith(".env.") for name in changed):
            raise DeployError("Release altera configuração operacional ou caminho privado; atualização bloqueada.")
        current = git_paths("ls-tree", "-r", "--name-only", "-z", self.old)
        candidate = git_paths("ls-tree", "-r", "--name-only", "-z", self.release)
        if any(name.startswith(PRIVATE_PREFIXES) or name == ".env" or name.startswith(".env.")
               for name in candidate):
            raise DeployError("Release contém caminho privado versionado.")
        for name in candidate - current:
            target = ROOT / name
            if target.exists() or target.is_symlink() or any(parent.is_file() or parent.is_symlink()
                                                        for parent in target.parents if parent != ROOT and ROOT in parent.parents):
                raise DeployError("Release sobrescreveria caminho local ignorado ou privado.")

    def verify_active_release(self):
        self.active_release = read_release_record()
        if self.active_release != self.old:
            raise DeployError("HEAD difere do SHA implantado; reconciliação manual obrigatória.")

    def preflight(self):
        command([str(ROOT / ".venv/bin/python"), "manage.py", "migrate", "--check", "--noinput",
                 "--settings=config.settings.preview"], env=self.env)
        command([str(ROOT / ".venv/bin/python"), "manage.py", "check",
                 "--settings=config.settings.preview"], env=self.env)
        code = ("from django.conf import settings; from django.db import connection; "
                "from config.preview_safety import validate_preview_connection; "
                "from apps.core.health import redis_probe; "
                "validate_preview_connection(settings.SETTINGS_MODULE,settings.DATABASES,connection); "
                "assert redis_probe(), 'Redis Preview indisponível'")
        command([str(ROOT / ".venv/bin/python"), "manage.py", "shell", "--settings=config.settings.preview",
                 "-c", code], env=self.env, timeout=15)
        if not unit_active("mivote-preview-redis.service"):
            raise DeployError("Redis Preview inativo.")
        for unit in (UNITS[0], UNITS[2], UNITS[3]):
            if not unit_active(unit):
                raise DeployError(f"Unidade Preview inativa: {unit}.")
        for host in ("mivote-dev.miroutepe.com.br", "mivote-ceo.miroutepe.com.br"):
            if probe(host) != 403:
                raise DeployError("Preview atual não bloqueia HTTP sem JWT.")

    def stop_writers(self):
        self.services_stopped = True
        for unit in UNITS:
            command(["systemctl", "--user", "stop", unit])
        assert_writers_stopped()
        self.log("services_stopped")

    def backup_data(self):
        self.backup = STATE / "deploy-backups" / f"{self.old[:12]}-{int(time.time())}"
        self.backup.mkdir(mode=0o700, parents=True, exist_ok=False)
        self.log_file = self.backup / "events.jsonl"
        dump = self.backup / "database.dump"
        pg_env = {**self.env, "PGPASSWORD": self.env["MIVOTE_PREVIEW_DB_PASSWORD"]}
        command(["pg_dump", "-Fc", "--no-owner", "--no-acl", "-h", "127.0.0.1", "-p", "5432",
                 "-U", "mivote_dev_user", "-f", str(dump), "mivote_dev_db"], env=pg_env, timeout=900)
        if not dump.is_file() or dump.stat().st_size < 1024:
            raise DeployError("Dump PostgreSQL vazio ou inválido.")
        command(["pg_restore", "--list", str(dump)], env=pg_env)
        original = manifest(STATIC)
        shutil.copytree(STATIC, self.backup / "staticfiles", symlinks=False)
        if original != manifest(self.backup / "staticfiles"):
            raise DeployError("Backup de estáticos não confere.")
        (self.backup / "manifest.json").write_text(json.dumps({"old": self.old,
            "target": self.release, "database_sha256": digest(dump), "static_manifest": original}))
        self.backup_valid = True
        self.log("backup_verified")

    def update(self):
        self.update_started = True
        command(["git", "merge", "--ff-only", self.release])
        self.code_changed = True
        assert_git_state(self.release)
        command([str(ROOT / ".venv/bin/python"), "manage.py", "check", "--settings=config.settings.preview"], env=self.env)
        command([str(ROOT / ".venv/bin/python"), "manage.py", "migrate", "--check", "--noinput",
                 "--settings=config.settings.preview"], env=self.env)
        self.static_changed = True
        command([str(ROOT / ".venv/bin/python"), "manage.py", "collectstatic", "--noinput",
                 "--settings=config.settings.preview"], env=self.env, timeout=900)
        self.log("release_updated")

    def start_services(self):
        self.restart_started_at = datetime.now(timezone.utc)
        for unit in ("mivote-preview-nginx.service", "mivote-preview-daphne.service",
                     "mivote-preview-deadlines.timer"):
            command(["systemctl", "--user", "start", unit])
        self.services_stopped = False

    def validate(self, *, require_fresh=True):
        if require_fresh and self.restart_started_at is None:
            raise DeployError("Instante de reinício ausente; heartbeat não verificável.")
        deadline = time.monotonic() + 90
        code = ("from apps.core.health import operational_snapshot; "
                "from config.preview_safety import validate_preview_connection; "
                "from django.conf import settings; from django.db import connection; "
                "from datetime import datetime; "
                "validate_preview_connection(settings.SETTINGS_MODULE,settings.DATABASES,connection); "
                "s=operational_snapshot(); assert s['ready'] and s['redis'] and s['database'] and s['deadlines']")
        if require_fresh:
            code += ("; assert s['last_deadline_success_at'] and "
                     "datetime.fromisoformat(s['last_deadline_success_at']) > "
                     f"datetime.fromisoformat('{self.restart_started_at.isoformat()}')")
        while time.monotonic() < deadline:
            try:
                for unit in (UNITS[0], UNITS[2], UNITS[3], "mivote-preview-redis.service"):
                    if not unit_active(unit):
                        raise DeployError(f"Unidade Preview inativa após reinício: {unit}.")
                for host in ("mivote-dev.miroutepe.com.br", "mivote-ceo.miroutepe.com.br"):
                    if probe(host) != 403 or probe(host, "/health/") != 403:
                        raise DeployError("HTTP sem JWT não foi bloqueado.")
                command([str(ROOT / ".venv/bin/python"), "manage.py", "shell", "--settings=config.settings.preview",
                         "-c", code], env=self.env, timeout=10)
                self.log("validated")
                return
            except (DeployError, urllib.error.URLError, TimeoutError):
                time.sleep(2)
        raise DeployError("Readiness, heartbeat SmartFlow ou bloqueio JWT não confirmado em 90 segundos.")

    def rollback(self):
        if not self.backup_valid or not self.code_changed:
            return
        for unit in UNITS:
            command(["systemctl", "--user", "stop", unit])
        assert_writers_stopped()
        assert_git_state(self.release)
        if self.static_changed:
            candidate = Path(tempfile.mkdtemp(prefix="preview-static-", dir=ROOT))
            try:
                shutil.copytree(self.backup / "staticfiles", candidate / "staticfiles")
                saved = json.loads((self.backup / "manifest.json").read_text())["static_manifest"]
                if manifest(candidate / "staticfiles") != saved:
                    raise DeployError("Restauração de estáticos não confere.")
                failed = ROOT / f".preview-staticfiles.failed-{uuid.uuid4().hex}"
                STATIC.rename(failed)
                (candidate / "staticfiles").rename(STATIC)
            finally:
                shutil.rmtree(candidate, ignore_errors=True)
        command(["git", "restore", "--source", self.old, "--staged", "--worktree", "--", "."])
        command(["git", "update-ref", f"refs/heads/{BRANCH}", self.old, self.release])
        assert_git_state(self.old)
        self.log("code_and_static_rolled_back")

    def apply(self):
        os.umask(0o077)
        self.check_context()
        with self.lock():
            self.check_context()
            self.verify_active_release()
            print("Preview: lock adquirido e checkout confirmado.", flush=True)
            self.load_environment()
            command(["git", "fetch", "--no-tags", "origin", BRANCH], timeout=90)
            self.verify_target()
            print("Preview: release remoto e avanço fast-forward validados.", flush=True)
            self.preflight()
            print("Preview: banco, Redis, migrations e bloqueio JWT verificados.", flush=True)
            def interrupted(signum, frame):
                raise DeployError("Implantação interrompida; recuperação controlada iniciada.")
            previous = signal.signal(signal.SIGTERM, interrupted)
            publication_started = False
            try:
                try:
                    self.stop_writers()
                    print("Preview: timer e serviços HTTP parados.", flush=True)
                    self.backup_data()
                    print("Preview: backup PostgreSQL e estáticos verificados.", flush=True)
                    self.update()
                    print("Preview: código e estáticos atualizados.", flush=True)
                    self.start_services()
                    self.validate()
                    publication_started = True
                    write_release_record(self.release, "deploy")
                except BaseException:
                    if publication_started:
                        try:
                            recorded = read_release_record()
                        except Exception:
                            raise DeployError("Publicação do registro indeterminada; recuperação manual obrigatória.")
                        if recorded != self.old:
                            raise DeployError("Registro do release publicado ou divergente; recuperação manual obrigatória.")
                    if self.update_started:
                        try:
                            head = git("rev-parse", "HEAD")
                            if head not in (self.old, self.release):
                                raise DeployError("HEAD inesperado após merge.")
                            assert_git_state(head)
                            self.code_changed = head == self.release
                        except Exception as exc:
                            raise DeployError("Estado Git após merge não verificável; escritores exigem recuperação manual.") from exc
                    if self.backup_valid and self.code_changed:
                        try:
                            self.rollback()
                        except Exception as exc:
                            raise DeployError("Rollback inseguro ou parada não confirmada; release ativo não alterado. Serviços e dados exigem recuperação manual.") from exc
                        try:
                            self.start_services()
                            self.validate()
                        except Exception as exc:
                            self.stop_after_failed_validation("Rollback de código efetuado, mas serviços antigos não foram validados.", exc)
                    elif not self.code_changed and self.services_stopped:
                        try:
                            self.start_services()
                            self.validate()
                        except Exception as exc:
                            self.stop_after_failed_validation("Release antigo não foi validado após falha.", exc)
                    raise
            finally:
                signal.signal(signal.SIGTERM, previous)
            print(f"Preview atualizado: {self.old[:12]} -> {self.release[:12]}; backup em {self.backup}")

    def stop_after_failed_validation(self, message, cause):
        failures = []
        for unit in UNITS:
            try:
                command(["systemctl", "--user", "stop", unit])
            except Exception:
                failures.append(unit)
        try:
            assert_writers_stopped()
        except Exception:
            failures.append("confirmação de inatividade")
        if failures:
            raise DeployError(f"{message} Parada não confirmada ({', '.join(failures)}); recuperação manual obrigatória.") from cause
        raise DeployError(f"{message} Serviços parados; recuperação manual obrigatória.") from cause

    def bootstrap(self):
        if not SHA.fullmatch(self.release or ""):
            raise DeployError("--bootstrap exige SHA completo de 40 caracteres.")
        os.umask(0o077)
        self.check_context()
        with self.lock():
            self.check_context()
            if RELEASE_RECORD.exists() or RELEASE_RECORD.is_symlink():
                raise DeployError("Registro já existe; bootstrap não pode sobrescrevê-lo.")
            if git("cat-file", "-t", self.release) != "commit":
                raise DeployError("SHA informado não é commit local.")
            command(["git", "merge-base", "--is-ancestor", self.release, self.old])
            self.load_environment()
            self.preflight()
            # A running process can have loaded older code than HEAD. The operator must
            # provide the independently verified deployed SHA; this check cannot infer it.
            self.validate(require_fresh=False)
            write_release_record(self.release, "bootstrap")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Atualização controlada do Preview privado")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--plan", action="store_true")
    group.add_argument("--apply", metavar="SHA40")
    group.add_argument("--bootstrap", metavar="SHA40")
    parser.add_argument("--confirm-active", metavar="SHA40")
    args = parser.parse_args(argv)
    deployment = Deployment(args.apply or args.bootstrap)
    try:
        deployment.check_context()
        if args.bootstrap:
            if args.confirm_active != args.bootstrap:
                raise DeployError("Bootstrap exige --confirm-active com o mesmo SHA verificado pelo operador.")
            deployment.bootstrap()
            print(f"Release ativo registrado após validação: {args.bootstrap[:12]}")
            return 0
        if args.confirm_active:
            raise DeployError("--confirm-active é exclusivo do bootstrap.")
        if not args.apply:
            remote = git("rev-parse", REMOTE)
            try:
                active = read_release_record()
            except DeployError:
                active = "NÃO REGISTRADO"
            print(f"Preview: plano somente leitura. HEAD={deployment.old}; release ativo={active}; remoto rastreado={remote}. "
                  "Este modo não consulta o GitHub nem altera serviços. Em --apply: fetch, validação "
                  "do SHA aprovado, bloqueio de migrations/dependências, preflight, parada, backup, "
                  "fast-forward, collectstatic, reinício e health.")
            return 0
        deployment.apply()
        return 0
    except (DeployError, OSError, subprocess.TimeoutExpired) as exc:
        reason = str(exc) if isinstance(exc, DeployError) else type(exc).__name__
        print(f"Preview não atualizado: {reason} Verificar estado, backup e serviços; sem restauração automática do banco.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
