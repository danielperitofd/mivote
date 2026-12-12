#!/usr/bin/env bash
set -euo pipefail

cd /var/www/mivote_demo
if [[ $(pwd -P) != /var/www/mivote_demo ]]; then
  echo 'Diretório DEMO inesperado' >&2
  exit 1
fi
if [[ $(git branch --show-current) != mivote-3.0-django ]]; then
  echo 'Branch DEMO inesperada' >&2
  exit 1
fi
if [[ -n $(git status --porcelain --untracked-files=all) ]]; then
  echo 'Release DEMO com alterações não versionadas' >&2
  exit 1
fi
env_file=/etc/mivote-demo/demo.env
if [[ ! -f $env_file || -L $env_file || $(stat -c %a "$env_file") != 600 ]]; then
  echo 'Arquivo DEMO ausente, symlink ou sem modo 600' >&2
  exit 1
fi
# Variáveis são fornecidas pelo loader literal do deploy; não executar demo.env como shell.
if [[ ${DJANGO_SETTINGS_MODULE:-} != config.settings.demo ]]; then
  echo 'Settings DEMO obrigatórias' >&2
  exit 1
fi
.venv/bin/python manage.py check --deploy --settings=config.settings.demo
.venv/bin/python -m pip check
.venv/bin/python - <<'PY'
import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.demo')
django.setup()
from django.conf import settings
from django.db import connection
from config.demo_safety import validate_demo_connection
validate_demo_connection(settings.SETTINGS_MODULE, settings.DATABASES, connection)
print('Identidade PostgreSQL DEMO validada')
PY
.venv/bin/python - <<'PY'
import os
import redis
from urllib.parse import urlsplit
url = os.environ['MIVOTE_DEMO_REDIS_URL']
parts = urlsplit(url)
assert parts.hostname == '127.0.0.1' and parts.port == 6381 and parts.password
assert redis.Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2).ping()
print('Redis exclusivo DEMO validado')
PY
echo 'Preflight DEMO aprovado; serviços e Cloudflare não foram alterados.'
