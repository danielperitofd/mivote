#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/dev-common.sh"
dev_root
[[ ! -e "$DEV_ENV" && ! -L "$DEV_ENV" ]] || { echo 'Configuração DEV já existe; segredo preservado.'; exit 0; }
[[ -x .venv/bin/python ]] || { echo 'Venv DEV ausente.' >&2; exit 1; }
mkdir -p "$DEV_STATE"
chmod 700 "$DEV_STATE"
read -r -s -p 'Senha exclusiva do banco MiVote DEV: ' db_password
printf '\n'
[[ -n "$db_password" ]] || { echo 'Senha vazia.' >&2; exit 1; }
dev_secret="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(64))')"
export DJANGO_SETTINGS_MODULE=config.settings.development
export MIVOTE_DEV_SECRET_KEY="$dev_secret"
export MIVOTE_DEV_DB_PASSWORD="$db_password"
dev_check_database
{
  printf 'DJANGO_SETTINGS_MODULE=%q\n' config.settings.development
  printf 'MIVOTE_DEV_SECRET_KEY=%q\n' "$dev_secret"
  printf 'MIVOTE_DEV_DB_PASSWORD=%q\n' "$db_password"
} > "$DEV_ENV"
chmod 600 "$DEV_ENV"
unset db_password dev_secret
echo 'Configuração DEV salva. Use scripts/start-dev.sh.'
