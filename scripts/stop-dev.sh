#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/dev-common.sh"
dev_root
[[ -f "$DEV_PID" ]] || { echo 'Nenhum PID MiVote DEV registrado; nenhuma ação tomada.'; exit 0; }
saved_pid="$(cat "$DEV_PID")"
if ! dev_owned_process "$saved_pid"; then
  echo 'PID registrado não foi comprovado como MiVote DEV. Nenhuma ação tomada.' >&2
  exit 1
fi
kill -TERM "$saved_pid"
for _ in {1..20}; do
  if ! kill -0 "$saved_pid" 2>/dev/null; then
    rm -f -- "$DEV_PID"
    echo 'MiVote DEV encerrado.'
    exit 0
  fi
  sleep 0.5
done
echo 'Processo ainda ativo; nenhuma parada forçada foi feita.' >&2
exit 1
