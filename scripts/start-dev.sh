#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/dev-common.sh"
dev_root
dev_load
[[ -x .venv/bin/python ]] || { echo 'Venv DEV ausente.' >&2; exit 1; }
if [[ -f "$DEV_PID" ]]; then
  saved_pid="$(cat "$DEV_PID")"
  if dev_owned_process "$saved_pid"; then echo "MiVote DEV já está ativo (PID $saved_pid)."; exit 0; fi
  echo 'PID registrado não pertence ao MiVote DEV. Verifique manualmente; nenhuma ação foi tomada.' >&2
  exit 1
fi
if ! dev_port_free; then
  echo 'Porta 8095 ocupada. Processo desconhecido não será interrompido.' >&2
  exit 1
fi
dev_check_database
nohup "$DEV_ROOT/.venv/bin/python" manage.py runserver "$DEV_ADDR" --noreload --settings=config.settings.development >> "$DEV_LOG" 2>&1 &
server_pid=$!
printf '%s\n' "$server_pid" > "$DEV_PID"
sleep 2
if ! dev_owned_process "$server_pid"; then
  echo 'Servidor DEV não iniciou; consulte .dev-local/server.log.' >&2
  exit 1
fi
echo "MiVote DEV ativo em http://$DEV_ADDR/ (PID $server_pid)."
