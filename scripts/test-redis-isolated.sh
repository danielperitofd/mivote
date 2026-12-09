#!/usr/bin/env bash
set -euo pipefail

cd /var/www/mivote_dev
[[ "$(git branch --show-current)" == mivote-3.0-django ]] || { echo 'Branch inesperada' >&2; exit 1; }
[[ -x .venv/bin/python ]] || { echo 'Venv ausente' >&2; exit 1; }
command -v redis-server >/dev/null || { echo 'redis-server ausente' >&2; exit 1; }
port="${MIVOTE_REDIS_TEST_PORT:-6397}"
[[ "$port" =~ ^[0-9]+$ && "$port" -ge 1024 && "$port" -le 65535 ]] || { echo 'Porta inválida' >&2; exit 1; }
if ! .venv/bin/python -c 'import socket,sys
try:
 s=socket.socket(); s.bind(("127.0.0.1",int(sys.argv[1]))); s.close()
except PermissionError:
 print("Sandbox impede abrir socket loopback; nenhuma instância iniciada",file=sys.stderr); sys.exit(1)
except OSError:
 print("Porta ocupada; nenhuma instância iniciada",file=sys.stderr); sys.exit(1)' "$port"; then exit 1; fi
umask 077
workdir="$(mktemp -d "$PWD/.beta-redis.XXXXXX")"
redis_pid=''
cleanup() {
  if [[ -n "$redis_pid" ]] && kill -0 "$redis_pid" 2>/dev/null; then
    kill -TERM "$redis_pid"
    wait "$redis_pid" || true
  fi
  [[ "$workdir" == "$PWD"/.beta-redis.* ]] && rm -rf -- "$workdir"
}
trap cleanup EXIT
redis-server --bind 127.0.0.1 --port "$port" --protected-mode yes --save '' --appendonly no --dir "$workdir" > "$workdir/redis.log" 2>&1 &
redis_pid=$!
for _ in {1..30}; do
  if .venv/bin/python -c 'import socket,sys; s=socket.create_connection(("127.0.0.1",int(sys.argv[1])),timeout=.2); s.close()' "$port" 2>/dev/null; then break; fi
  sleep .1
done
kill -0 "$redis_pid" || { echo 'Redis temporário falhou' >&2; exit 1; }
MIVOTE_RUN_REDIS_INTEGRATION=1 MIVOTE_REDIS_TEST_ISOLATED=1 MIVOTE_REDIS_TEST_URL="redis://127.0.0.1:$port/0" .venv/bin/python manage.py test tests.test_redis_live_sessions --settings=config.settings.test
