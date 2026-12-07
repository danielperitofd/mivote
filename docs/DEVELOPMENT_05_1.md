# Missão 05.1 — Django DEV persistente local

## Configuração

`config.settings.development` exige `MIVOTE_DEV_SECRET_KEY` e `MIVOTE_DEV_DB_PASSWORD` sem valores padrão. Nome, usuário, host e porta são fixos: `mivote_dev_db`, `mivote_dev_user`, `127.0.0.1`, `5432`. Variáveis genéricas `POSTGRES_*` não escolhem o destino DEV. `DEBUG` fica ativo somente neste módulo; hosts permitidos são apenas loopback local. E-mail sai pelo backend de console. OAuth Google não é necessário para a conta local demonstrativa.

O comando `create_demo_user` só aceita `config.settings.development` com a identidade exata do banco DEV. Ele usa `demo@mivote.invalid`, pede a senha no terminal sem ecoá-la, cria um usuário comum com e-mail marcado como verificado somente nesse banco, chama `provision_personal_tenant` e preserva o plano Free e a associação owner. Reexecutá-lo não cria outra conta nem troca a senha. Uma conta existente inconsistente interrompe o comando para regularização manual.

O executor de testes recusa `config.settings.development`. A suíte SQLite usa exclusivamente `config.settings.test` e `:memory:`. O módulo de testes PostgreSQL permanece separado e exige autorização expressa; não foi usado aqui.

## Procedimento do proprietário no terminal convencional

Executar em `/var/www/mivote_dev/`, em um terminal local. As leituras de senha não aparecem no histórico nem na tela. O terminal mantém as variáveis somente até seu encerramento.

```bash
cd /var/www/mivote_dev
export DJANGO_SETTINGS_MODULE=config.settings.development
export MIVOTE_DEV_SECRET_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(64))')"
read -r -s -p 'Senha do banco DEV: ' MIVOTE_DEV_DB_PASSWORD
printf '\n'
export MIVOTE_DEV_DB_PASSWORD
```

Verificar configuração e identidade da conexão antes de qualquer migração. O segundo comando faz apenas leitura da identidade da conexão; deve mostrar exatamente `mivote_dev_db`, `mivote_dev_user`, `127.0.0.1` e `5432`.

```bash
.venv/bin/python manage.py check
.venv/bin/python manage.py shell -c "from django.db import connection; from config.dev_safety import validate_dev_target; from django.conf import settings; validate_dev_target(settings.SETTINGS_MODULE, settings.DATABASES); c=connection.cursor(); c.execute('select current_database(), current_user, host(inet_server_addr()), inet_server_port()'); actual=c.fetchone(); expected=('mivote_dev_db','mivote_dev_user','127.0.0.1',5432); print(actual); assert actual == expected, 'Conexão DEV inesperada'"
```

Somente após a verificação bem-sucedida:

```bash
.venv/bin/python manage.py migrate --plan
.venv/bin/python manage.py migrate
.venv/bin/python manage.py init_plans
.venv/bin/python manage.py create_demo_user
.venv/bin/python manage.py runserver 127.0.0.1:8095
```

Abrir `http://127.0.0.1:8095/` e entrar com `demo@mivote.invalid` e a senha criada interativamente. O dashboard fica em `/workspace/`; as apresentações, em `/presentations/`. O servidor vinculado ao loopback não publica o DEV na internet. Se a identidade da conexão não coincidir, interromper antes de `migrate`.

## Evidências e limites

Na sandbox foram executados somente testes com SQLite em memória, `check` e inspeção de migrações com `config.settings.test`. Não houve conexão, migração ou gravação no PostgreSQL. A suíte encontrou 64 testes: 60 executados com sucesso e quatro ignorados. A validação de conexão persistente e o fluxo no navegador dependem da execução pelo proprietário. O protótipo e as interfaces da Missão 05 não foram alterados nesta etapa.
