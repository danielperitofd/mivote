#!/usr/bin/env bash
set -euo pipefail
root="$(realpath "$(dirname "${BASH_SOURCE[0]}")/..")"
[[ "$root" == /var/www/mivote_dev ]] || { echo 'Checkout DEV inesperado.' >&2; exit 1; }
"$root/scripts/stop-dev.sh"
"$root/scripts/start-dev.sh"
