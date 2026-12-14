#!/usr/bin/env bash
set -euo pipefail

cd /var/www/mivote_dev
[[ "$(git branch --show-current)" == mivote-3.0-django ]] || { echo 'Branch inesperada' >&2; exit 1; }
[[ "${DJANGO_SETTINGS_MODULE:-}" == config.settings.preview ]] || { echo 'Settings PREVIEW obrigatórias' >&2; exit 1; }
[[ "$(id -un)" == mivote-preview ]] || { echo 'Execute como usuário mivote-preview' >&2; exit 1; }

.venv/bin/python manage.py check --settings=config.settings.preview
.venv/bin/python manage.py shell --settings=config.settings.preview -c \
  'from django.conf import settings; from django.db import connection; from django.core.cache import cache; from config.preview_safety import validate_preview_connection; validate_preview_connection(settings.SETTINGS_MODULE, settings.DATABASES, connection); cache.set("preview:preflight", "ok", 10); assert cache.get("preview:preflight") == "ok"; print("Identidades PostgreSQL e Redis PREVIEW verificadas")'
