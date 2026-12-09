#!/usr/bin/env bash
set -euo pipefail

DEV_ROOT=/var/www/mivote_dev
DEV_STATE="$DEV_ROOT/.dev-local"
DEV_ENV="$DEV_STATE/dev.env"
DEV_PID="$DEV_STATE/server.pid"
DEV_LOG="$DEV_STATE/server.log"
DEV_ADDR=127.0.0.1:8095

dev_root() {
  [[ "$(realpath "$(dirname "${BASH_SOURCE[1]}")/..")" == "$DEV_ROOT" ]] || { echo 'Execute somente no checkout MiVote DEV.' >&2; exit 1; }
  cd "$DEV_ROOT"
  [[ "$(git branch --show-current)" == mivote-3.0-django ]] || { echo 'Branch DEV inesperada.' >&2; exit 1; }
  umask 077
}

dev_load() {
  [[ -f "$DEV_ENV" && ! -L "$DEV_ENV" ]] || { echo 'Configuração DEV ausente. Execute scripts/setup-dev.sh.' >&2; exit 1; }
  [[ "$(stat -c %a "$DEV_ENV")" == 600 ]] || { echo 'Permissão do arquivo DEV deve ser 600.' >&2; exit 1; }
  [[ "$(stat -c %u "$DEV_ENV")" == "$(id -u)" ]] || { echo 'Arquivo DEV pertence a outro usuário.' >&2; exit 1; }
  # Arquivo criado localmente pelo setup, protegido por proprietário e modo 600.
  source "$DEV_ENV"
  [[ "${DJANGO_SETTINGS_MODULE:-}" == config.settings.development && -n "${MIVOTE_DEV_SECRET_KEY:-}" && -n "${MIVOTE_DEV_DB_PASSWORD:-}" ]] || { echo 'Configuração DEV incompleta.' >&2; exit 1; }
  export DJANGO_SETTINGS_MODULE MIVOTE_DEV_SECRET_KEY MIVOTE_DEV_DB_PASSWORD
}

dev_check_database() {
  .venv/bin/python manage.py shell -c "from django.conf import settings; from django.db import connection; from config.dev_safety import validate_dev_target; validate_dev_target(settings.SETTINGS_MODULE, settings.DATABASES); c=connection.cursor(); c.execute('select current_database(), current_user, host(inet_server_addr()), inet_server_port()'); actual=c.fetchone(); expected=('mivote_dev_db','mivote_dev_user','127.0.0.1',5432); assert actual == expected, 'Conexão DEV inesperada'; print('Banco DEV validado')"
}

dev_owned_process() {
  local pid="$1" cmd cwd
  [[ "$pid" =~ ^[0-9]+$ && -r "/proc/$pid/cmdline" ]] || return 1
  cmd="$(tr '\0' ' ' < "/proc/$pid/cmdline")"
  cwd="$(readlink -f "/proc/$pid/cwd" 2>/dev/null || true)"
  [[ "$cwd" == "$DEV_ROOT" && "$cmd" == *"$DEV_ROOT/.venv/bin/python"* && "$cmd" == *'manage.py runserver 127.0.0.1:8095 --noreload --settings=config.settings.development'* ]]
}

dev_port_free() {
  .venv/bin/python -c "import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(('127.0.0.1', 8095)); s.close()" 2>/dev/null
}
