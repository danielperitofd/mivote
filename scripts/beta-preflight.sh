#!/usr/bin/env bash
set -euo pipefail

root=/srv/mivote-beta/current
env_file=/etc/mivote-beta/beta.env
[[ -e "$root" && "$(pwd -P)" == "$(realpath "$root")" ]] || { echo 'Execute somente em /srv/mivote-beta/current na VPS Beta' >&2; exit 1; }
[[ "$(git branch --show-current)" == mivote-3.0-django ]] || { echo 'Branch inesperada' >&2; exit 1; }
[[ -z "$(git status --porcelain --untracked-files=all)" ]] || { echo 'Release com alterações não versionadas' >&2; exit 1; }
[[ -f "$env_file" && ! -L "$env_file" && "$(stat -c %a "$env_file")" == 600 ]] || { echo 'Arquivo Beta ausente ou sem modo 600' >&2; exit 1; }
set -a
source "$env_file"
set +a
[[ "${DJANGO_SETTINGS_MODULE:-}" == config.settings.beta ]] || { echo 'Settings Beta obrigatórias' >&2; exit 1; }
[[ -x .venv/bin/python ]] || { echo 'Venv Beta ausente' >&2; exit 1; }
.venv/bin/python manage.py check --deploy --settings=config.settings.beta
.venv/bin/python manage.py shell --settings=config.settings.beta -c "from django.conf import settings; from django.db import connection; d=settings.DATABASES['default']; assert (d['NAME'],d['USER'],d['HOST'],str(d['PORT'])) == ('mivote_beta_db','mivote_beta_user','127.0.0.1','5432'); c=connection.cursor(); c.execute('select current_database(),current_user,host(inet_server_addr()),inet_server_port()'); assert c.fetchone() == ('mivote_beta_db','mivote_beta_user','127.0.0.1',5432), 'Banco Beta inesperado'; print('Banco Beta validado')"
.venv/bin/python -c "import os,redis; assert redis.Redis.from_url(os.environ['MIVOTE_BETA_REDIS_URL'],socket_connect_timeout=2,socket_timeout=2).ping(); print('Redis Beta validado')"
echo 'Pré-verificações Beta concluídas; nenhum serviço ou migration foi alterado.'
