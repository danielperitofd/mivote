# Missão 03 — identidade e espaços pessoais

## Estado

Implementação apenas no checkout da branch `mivote-3.0-django`. Não foi aplicada ao banco de produção, serviço Daphne, Nginx ou Cloudflare. A interface é uma página provisória de verificação, não o dashboard definitivo; os mockups de alta fidelidade continuam pendentes de aprovação.

## Fluxos e decisões

- Allauth mantém login por e-mail, confirmação obrigatória e CSRF. Google usa cadastro automático somente quando o primeiro e-mail do retorno é verificado e corresponde ao e-mail do usuário criado. A associação automática por coincidência de e-mail permanece desabilitada. Conta social vinculada e inativa é rejeitada. O provedor Google real não é chamado nos testes.
- Após login com e-mail verificado, o sinal `user_logged_in` chama o serviço de provisionamento. A rota `/workspace/` também recupera contas elegíveis previamente cadastradas que ainda não receberam espaço pessoal. Contas staff/superuser e inativas não são provisionadas automaticamente.
- `provision_personal_tenant` é transacional, bloqueia a linha do usuário no PostgreSQL e revalida `is_active`, `is_staff`, `is_superuser` e o e-mail verificado. `Plan.code` e `Tenant.personal_owner` são únicos no banco. Se o tenant nasce nesta transação, a associação de proprietário nasce na mesma transação. Se o tenant já existia, a associação deve existir e estar ativa com papel de proprietário; exclusão, suspensão, divergência de papel ou segundo proprietário bloqueiam o acesso. O login nunca recria associação excluída, reativa tenant/membership ou eleva papel. O plano Free só é atribuído quando o tenant não possui plano; plano contratado permanece intacto.
- `Tenant.plan` foi acrescentado como chave estrangeira opcional para preservar tenants existentes. A migração `tenants.0002_tenant_plan` foi gerada, mas não aplicada em produção. Tenants preexistentes podem ficar sem plano até reconciliação autorizada; o provisionamento pessoal corrige esse caso para o próprio tenant.
- Regularização administrativa: conferir a identidade do `personal_owner` e o histórico de suspensão no Django Admin; decidir explicitamente se a associação deve ser reativada ou recriada com papel de proprietário. Resolver qualquer segundo proprietário antes de liberar acesso. A exclusão do vínculo do proprietário pessoal é bloqueada no Django Admin, inclusive em lote; prefira suspensão por `is_active=False`. Exclusões feitas fora do Admin continuam bloqueando acesso e exigem recriação administrativa explícita. Registrar a decisão no histórico administrativo; não usar o login para contornar uma suspensão.
- `init_plans` cria Free publicado e Pro/Premium não publicados, sem preços e limites. O comando não foi executado em produção. O serviço cria somente Free por necessidade do fluxo.
- Seleção de tenant é via POST com CSRF e consulta de associação ativa no backend. Em tenant pessoal, o proprietário indicado por `personal_owner` precisa ter uma única associação ativa com papel de proprietário; outro membro não acessa o tenant enquanto essa integridade estiver quebrada. ID de tenant e UUID são identificadores, não autorização. O acesso global ao Django Admin continua limitado a `is_staff` e permissões Django, separado de papel e plano do tenant.
- Modelos `User`, `Tenant`, `Membership`, `Plan`, `Feature` e `PlanFeature` foram registrados no Django Admin. O formulário de criação de usuário usa `set_password`; edição exibe hash somente para leitura.

## Homologação necessária antes de implantação

1. Revisar a migração `0002` e fazer backup. Aplicá-la somente após aprovação e em janela controlada.
2. Ensaiar `migrate --plan`, migração, `init_plans`, provisionamento simultâneo e rollback em banco PostgreSQL **exclusivo de testes**. SQLite em memória não reproduz `SELECT FOR UPDATE` nem todas as regras de concorrência do PostgreSQL.
3. Validar callback Google real com conta nova, conta vinculada, conflito de e-mail, conta inativa e consentimento; os testes atuais simulam o provedor e a camada Allauth.
4. Confirmar Site do Django, domínio, envio SMTP de confirmação e redirecionamento HTTPS. Habilitar cadastro público somente após revisão de limite de taxa e monitoramento.
5. Revisar política de ativação de contas locais, retenção/LGPD e restrições de autorização por ação quando houver recursos de tenant.

## Banco PostgreSQL exclusivo de testes

`config.settings.test_postgresql` exige **somente** `MIVOTE_TEST_DB_NAME`, `MIVOTE_TEST_DB_USER`, `MIVOTE_TEST_DB_PASSWORD`, `MIVOTE_TEST_DB_HOST`, `MIVOTE_TEST_DB_PORT` e `MIVOTE_TEST_DB_APPROVED=1`; não usa `POSTGRES_*` como fallback. Exige exatamente `mivote_test_db`, `mivote_test_user`, `127.0.0.1:5432`, bem como `DATABASES["default"]["TEST"]["NAME"] = "mivote_test_db"`. `DJANGO_SECRET_KEY` é substituída por valor fictício de teste. Não carregar `.env` real.

O proprietário preparou `mivote_test_db` e `mivote_test_user` sem superusuário, `CREATEDB` ou `CREATEROLE`, com acesso a outros bancos negado pelo `pg_hba.conf`. Use `--keepdb` para reutilizar o banco dedicado preexistente; **a suíte altera e limpa esse banco**. Não reutilize um banco com dados que devam ser preservados.

Após exportar as seis variáveis acima em ambiente de homologação isolado, execute:

```bash
MIVOTE_TEST_DB_APPROVED=1 DJANGO_SETTINGS_MODULE=config.settings.test_postgresql .venv/bin/python manage.py test tests --keepdb
```

Os testes `test_postgresql_concurrency.py` usam `TransactionTestCase`, conexões separadas e duas threads para o mesmo usuário e para usuários distintos. Eles são ignorados na suíte SQLite.

O executor `config.test_safety.SafeTestRunner` valida settings, conexão e `TEST.NAME` antes da preparação do banco. `manage.py` rejeita configurações não isoladas antes de carregar Django; `apps.core.apps.CoreConfig.ready()` cobre entradas `django-admin` e `python -m django`, inclusive `--testrunner` alternativo. Executores próprios que chamem APIs internas diretamente fora desses pontos não são suportados. Separe desenvolvimento e produção por checkout/release e processo, nunca executando a suíte no processo de serviço.

**Homologação automatizada:** antes da auditoria 03.2, o proprietário informou 33/33 testes aprovados em PostgreSQL 16 (1,749 s). Após as correções 03.3, informou nova execução no banco isolado com `MIVOTE_TEST_DB_APPROVED=1`: **40/40 testes aprovados em 3,212 s, sem falhas ou testes ignorados**, preservando o banco de testes. O Codex não executou os testes PostgreSQL nesta auditoria. A homologação prática do Google OAuth, a separação operacional de desenvolvimento e produção e a implantação em produção continuam pendentes.

## Pendências operacionais e futuras

SMTP transacional, WebSockets e autenticação Redis, isolamento da conta Linux de serviço, auditoria de implantação, rate limiting, backups/restauração e revisão de privilégios CEO. A página provisória não cria enquetes, votos, checkout nem cobrança.

## Rollback proposto

Antes da publicação, reter o checkpoint anterior. Se a migração já tiver sido aplicada, retirar o código novo exige primeiro verificar se nenhum tenant recebeu plano, pois a reversão de `0002` remove `Tenant.plan`. Não executar rollback destrutivo sem exportação e reconciliação. Para falha no aplicativo, restaurar código anterior e configuração de serviço somente após avaliação do esquema e aprovação operacional.
