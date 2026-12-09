# Missão 05.1 — Django DEV persistente local

## Configuração

`config.settings.development` exige `MIVOTE_DEV_SECRET_KEY` e `MIVOTE_DEV_DB_PASSWORD` sem valores padrão. Nome, usuário, host e porta são fixos: `mivote_dev_db`, `mivote_dev_user`, `127.0.0.1`, `5432`. Variáveis genéricas `POSTGRES_*` não escolhem o destino DEV. `DEBUG` fica ativo somente neste módulo; hosts permitidos são apenas loopback local. E-mail sai pelo backend de console. OAuth Google não é necessário para a conta local demonstrativa.

O comando `create_demo_user` só aceita `config.settings.development` com a identidade exata do banco DEV. Ele usa `demo@mivote.invalid`, pede a senha no terminal sem ecoá-la, cria um usuário comum com e-mail marcado como verificado somente nesse banco, chama `provision_personal_tenant` e preserva o plano Free e a associação owner. Reexecutá-lo não cria outra conta nem troca a senha. Uma conta existente inconsistente interrompe o comando para regularização manual.

O executor de testes recusa `config.settings.development`. A suíte SQLite usa exclusivamente `config.settings.test` e `:memory:`. O módulo de testes PostgreSQL permanece separado e exige autorização expressa; não foi usado aqui.

## Procedimento histórico da Missão 05.1 — substituído

**Não usar este procedimento para novos reinícios:** ele gerava outra `SECRET_KEY` e invalidava cookies. O procedimento vigente está na atualização operacional 07.2 abaixo.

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

## Atualização operacional — Missão 07.2

O procedimento acima gerava uma `SECRET_KEY` nova a cada terminal. Isso invalida a assinatura das sessões HTTP antigas e pode causar `Session data corrupted`, perda do tenant ativo e redirecionamentos de status ao login. Para novos reinícios, utilizar os scripts abaixo. O arquivo `.dev-local/dev.env` é local, ignorado pelo Git, modo 600; o diretório tem modo 700. O segredo é gerado uma vez e preservado. Não compartilhar nem imprimir esse arquivo.

No terminal do proprietário, em `/var/www/mivote_dev`:

```bash
./scripts/setup-dev.sh
./scripts/start-dev.sh
```

`setup-dev.sh` solicita interativamente somente a senha do banco DEV, verifica por consulta somente leitura a identidade `mivote_dev_db / mivote_dev_user / 127.0.0.1:5432` e salva segredo e senha com permissão 600. Se a configuração já existe, não gera outra chave. `start-dev.sh` repete a validação do banco, verifica que a porta 8095 está livre e inicia o `runserver` ASGI do Daphne com `--noreload` em `127.0.0.1:8095`; esse comando DEV também serve os arquivos estáticos. O log e PID ficam em `.dev-local/`, ignorados pelo Git. Porta ocupada ou PID não comprovado interrompem o script sem matar outro processo. Não execute os scripts enquanto o servidor DEV atual estiver em uso sem planejar a troca.

Para desligar ou reiniciar **somente o processo iniciado pelos scripts**:

```bash
./scripts/stop-dev.sh
./scripts/restart-dev.sh
```

`stop-dev.sh` exige que PID, diretório de trabalho e linha de comando correspondam ao MiVote DEV antes de enviar SIGTERM. Não força encerramento. Um servidor antigo iniciado manualmente não será interrompido pelos scripts; encerrar esse processo manualmente somente após identificá-lo. Se a porta continuar ocupada, o script de início recusará a execução.

Depois de iniciar, abrir `http://127.0.0.1:8095/`. Se o navegador ainda tiver cookie assinado com segredo antigo, entrar novamente. A alteração de segredo invalida cookies antigos, mas não apaga apresentações, sessões ou votos do PostgreSQL. Sessões diretas do apresentador recuperam o tenant ativo **somente após** validar a membership autorizada; tenant explicitamente selecionado diferente continua bloqueado.

### Diagnóstico de uma sessão persistente, somente leitura

O proprietário pode executar este comando após carregar `.dev-local/dev.env` em seu terminal. Ele não altera o banco nem imprime segredos ou dados pessoais; informa existência, estado e IDs técnicos necessários para conferir a associação autorizada:

```bash
set -a; source .dev-local/dev.env; set +a
.venv/bin/python manage.py shell -c "from apps.live_sessions.models import LiveSession; s=LiveSession.objects.filter(pk='19fed067-44ad-4222-922c-b2e0eda81b7a').values('id','tenant_id','presenter_id','state').first(); print(s if s else 'Sessão não encontrada no banco DEV')"
```

Não executar esse diagnóstico contra produção. Se a sessão não existir no DEV verificado, o 404 é esperado. Se existir, conferir com o proprietário a conta autenticada e membership ativa sem desativar os filtros multi-tenant.
