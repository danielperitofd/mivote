# Fundação técnica — MiVote 3.0

## Estado e decisões

Esta missão cria apenas a fundação Django. O MVP estático (`index.html`, `assets/app.js`, `assets/style.css`, `config.js`, `database/schema.sql`) permanece como referência. Nenhum fluxo de enquete, voto, publicação, cobrança ou administração CEO foi implementado. A aplicação nova não importa Supabase.

- Django 5.2 LTS com usuário por e-mail e UUID definido antes da primeira migração.
- PostgreSQL é o banco de desenvolvimento e produção. Testes usam SQLite em memória, isolado do PostgreSQL; a compatibilidade das migrações com PostgreSQL ainda exige ensaio em banco exclusivo.
- `Tenant` e `Membership` exigem associação ativa para `tenant_for_user`. Usuário novo não recebe tenant ou privilégio global automaticamente; o provisionamento idempotente será implementado e testado na missão de identidade.
- Catálogo `Plan`, `Feature` e `PlanFeature` guarda capacidades configuráveis. Nenhum preço é publicado ou presumido.
- ASGI usa Channels no HTTP. A camada Redis está configurada para produção, sem consumidores WebSocket nem conexão Redis nesta fase.
- O endpoint `/health/` responde apenas `{"status":"ok"}`. É um sinal de processo, não uma sondagem de banco ou Redis.
- Tokens CSS são proposta de design. `templates/base.html` é estrutura mínima, não uma interface interna aprovada.

## Preparação local

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

Preencha `.env` em armazenamento protegido, sem versioná-lo. O Django não lê `.env` automaticamente: exporte as variáveis pelo seu gerenciador de processo ou carregue-as em uma sessão local segura. Use `DJANGO_SETTINGS_MODULE=config.settings.development` para desenvolvimento e `config.settings.production` apenas após preparar as variáveis e revisar o proxy. `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET` precisam ser configurados fora do Git. Callback previsto: `https://mivote.miroutepe.com.br/accounts/google/login/callback/`. Configure o mesmo URI no Google, o `Site` do Django com o domínio correto e envio de e-mail real antes de habilitar cadastro público. A vinculação de identidade Google a conta existente permanece bloqueada por padrão e precisa de fluxo verificado.

## Banco exclusivo — comandos propostos, não executados

Após aprovação operacional e conferência de backups, execute como administrador do PostgreSQL, em sessão apropriada e fora desta missão:

```sql
CREATE ROLE mivote_user LOGIN PASSWORD '<senha-forte-gerada-fora-do-git>';
CREATE DATABASE mivote_db OWNER mivote_user ENCODING 'UTF8';
REVOKE ALL ON DATABASE mivote_db FROM PUBLIC;
```

Verifique previamente se o role ou banco já existe. Não reutilize credenciais nem aplique migrações em bancos existentes. Depois de apontar as variáveis ao banco exclusivo, ensaie `python manage.py migrate --plan`, `python manage.py migrate`, `python manage.py check` e a suíte em ambiente separado. O teste atual usa apenas SQLite em memória.

## Verificações da fundação

```bash
DJANGO_SETTINGS_MODULE=config.settings.test .venv/bin/python manage.py check
DJANGO_SETTINGS_MODULE=config.settings.test .venv/bin/python manage.py makemigrations --check --dry-run
DJANGO_SETTINGS_MODULE=config.settings.test .venv/bin/python manage.py test tests
DJANGO_SETTINGS_MODULE=config.settings.test .venv/bin/python -m compileall -q apps config tests manage.py
```

Executadas em 2026-12-06: compilação de sintaxe sem erro; `check` sem problemas; `makemigrations --check --dry-run` sem alterações; 4 testes aprovados em SQLite em memória; importação ASGI retornou `ProtocolTypeRouter`; callback Google resolvido como `/accounts/google/login/callback/`. `check --deploy` com variáveis fictícias concluiu com avisos W005 e W021, pois HSTS para subdomínios e preload aguardam avaliação de todos os sistemas no domínio, e W009 porque a chave usada apenas nesse check era deliberadamente fictícia e curta. Não houve teste de conexão PostgreSQL ou Redis.

## Implantação futura e riscos

Não publique ainda. Antes de usar Daphne na porta interna 8082, inventarie recursos, permissões, rota de proxy, cabeçalhos, backups e impacto nos outros sistemas. O `SECURE_PROXY_SSL_HEADER` confia em `X-Forwarded-Proto`; garanta que apenas o Nginx confiável alcança Daphne e substitui o cabeçalho recebido do cliente. Restrinja bind a loopback, configure HTTPS, e-mail e Redis exclusivos, monitore saúde e prepare rollback. `check --deploy` deve ser repetido com configuração de produção real.

Faltam: limites de taxa, CSP, auditoria de ações sensíveis, política de retenção/LGPD, provisionamento de tenant, permissões por ação, fluxos de conta completos, ensaio PostgreSQL, restauração, OAuth ponta a ponta e testes de segurança e concorrência das futuras rotas. Nenhuma interface definitiva deve ser criada antes dos mockups de alta fidelidade aprovados.
