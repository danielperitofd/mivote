#!/usr/bin/env bash
set -euo pipefail
exec /var/www/mivote_dev/.venv/bin/python /var/www/mivote_dev/scripts/deploy_preview.py "$@"
