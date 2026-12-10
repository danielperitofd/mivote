# MiVote 3.0 — pacote de Beta privada

**Estado em 2026-12-09:** arquivos preparados no checkout DEV; nenhuma implantação, DNS, serviço, banco persistente ou Redis compartilhado foi alterado. A Beta deve usar VPS/Ubuntu limpo e confiável. Os problemas conhecidos de permissões do servidor atual impedem usá-lo como destino, mesmo atrás de HTTPS ou Cloudflare.

## Escopo e gates

Objetivo: apresentadores convidados criam apresentações e sessões; participantes entram por PIN/QR sem conta. Cadastro público de apresentadores e login Google ficam fechados em `config.settings.beta`, inclusive no backend. Convite administrativo cria conta comum com senha solicitada sem eco e envia confirmação real de e-mail via SMTP. Nenhum checkout, cobrança ou painel CEO completo é publicado como recurso disponível.

O modelo Nginx devolve 404 para `/admin/` na origem pública. Operações administrativas iniciais usam comandos locais na VPS; qualquer futuro acesso web ao admin exige VPN/IP restrito, rate limiting e autorização separada. O backend Django continua exigindo superusuário quando acessado diretamente.

Antes de abrir convites: homologar WSS no navegador, Redis entre processos, concorrência PostgreSQL, executor de prazos, confirmação por e-mail, QR em celular externo, backup/restauração e testes de isolamento. `health/` informa apenas que o processo HTTP responde; usar também `scripts/beta-preflight.sh` para validar banco e Redis. Rate limiting de PIN e tentativa de WebSocket usa cache Redis compartilhado na Beta. Dimensionar limite de participantes/conexões após teste de carga; o produto ainda não impõe cota operacional por sessão.

## Requisitos da VPS independente

- Sistema Ubuntu LTS íntegro, atualizações de segurança, usuário de serviço dedicado `mivote-beta`, firewall e acesso administrativo restrito. Não copiar o banco, os cookies, a chave secreta nem credenciais do DEV ou da produção atual.
- Python compatível com o `requirements.txt` e venv próprio; PostgreSQL com banco e role exclusivos; Redis em loopback na porta 6381 com senha exclusiva; Nginx e certificado TLS válido. Só 80/443 devem ser acessíveis externamente. Daphne escuta apenas 127.0.0.1:8082.
- DNS proposto `beta.mivote.miroutepe.com.br`; `MIVOTE_BETA_HOST` permite outro hostname. Configurar DNS e certificado apenas após aprovação de publicação. O proxy deve sobrescrever `Host` e `X-Forwarded-Proto` e encaminhar `Upgrade`/`Connection` para WSS; não confiar em cabeçalhos enviados diretamente por clientes.
- Volume protegido para backups PostgreSQL e cópia externa cifrada com restauração ensaiada. Logs sem cookies, tokens, senha, payloads de voto ou chaves. Política de retenção e monitoramento aprovados antes de convidar terceiros.

## Configuração e arquivos preparados

| Arquivo | Finalidade |
| --- | --- |
| `config/settings/beta.py` | DEBUG desligado, host/origem únicos, cookies/CSRF seguros, banco e Redis Beta, cache compartilhado, SMTP, QR HTTPS e cadastro fechado. |
| `deploy/beta/beta.env.example` | Nomes das variáveis, apenas valores fictícios. Copiar fora do Git para `/etc/mivote-beta/beta.env` (modo 600). |
| `deploy/beta/nginx.conf.example` | TLS, estáticos, proxy HTTP/WebSocket e loopback. Revisar certificados e paths antes de instalar. |
| `deploy/beta/mivote-beta-*.service`, `*.timer`, `redis.conf.example` | Unidades modelo Daphne, Redis e executor periódico; **não instaladas**. |
| `scripts/beta-preflight.sh` | Recusa diretório/branch inesperados; verifica settings, identidade do banco e Redis. |
| `scripts/test-redis-isolated.sh` | Sobe Redis temporário em loopback:6397, executa apenas o teste opt-in e encerra seu próprio processo. |
| `scripts/ws-handshake-probe.py` | Probe manual de WS/WSS com cookie informado sem eco, snapshot e heartbeat. |

O arquivo Beta sensível deve ser propriedade do usuário operacional autorizado, sem symlink e modo 600. O exemplo **não** pode ser usado como credencial. A URL Redis Beta deve apontar à instância exclusiva em loopback; bancos lógicos Redis não são fronteiras de segurança. A configuração `requirepass` real deve ser inserida no arquivo Redis fora do Git e corresponder à URL do ambiente.

## Instalação futura na VPS confiável

Estes comandos são para execução posterior pelo proprietário/administrador **na VPS nova**, depois de revisar paths, usuário, DNS, TLS, backup e janela de implantação. Não foram executados no servidor atual.

1. Instalar pacotes do sistema necessários (Python/venv, PostgreSQL, Redis, Nginx e ferramenta de certificados) pela política da VPS. Criar usuário de serviço sem privilégios administrativos e diretório `/srv/mivote-beta/current` de propriedade dele. Clonar a branch `mivote-3.0-django` em release imutável; verificar hash aprovado antes de apontar `current`.
2. Criar role PostgreSQL `mivote_beta_user` **sem superuser, createdb ou createrole** e banco `mivote_beta_db` pertencente somente a essa role. Definir senha interativamente no `psql` com `\password mivote_beta_user`; restringir `CONNECT` de `PUBLIC`. Configurar `pg_hba.conf` da VPS para loopback e autenticação forte. Nenhuma role/DB existente do servidor atual é reutilizada.
3. Criar venv no release e instalar `requirements.txt` com `pip` do venv. Preparar `/etc/mivote-beta/beta.env` com valores exclusivos, modo 600; usar o modelo. `MIVOTE_BETA_SECRET_KEY` precisa ser estável entre reinícios. Preparar Redis dedicado com senha aleatória e arquivo `redis.conf` modo 600, bind loopback. Não executar FLUSHALL/FLUSHDB.
4. Verificar identidade e configuração **antes** de migrar: `cd /srv/mivote-beta/current && ./scripts/beta-preflight.sh`. Se houver falha, parar. Fazer backup antes de cada migração posterior. Conferir `manage.py migrate --plan --settings=config.settings.beta`; só então, com aprovação da janela, executar `manage.py migrate --settings=config.settings.beta`, `manage.py init_plans --settings=config.settings.beta` e `manage.py collectstatic --noinput --settings=config.settings.beta` com ambiente Beta carregado.
5. Instalar os modelos de unidade após revisão. Ativar Redis Beta, Daphne e timer de deadlines apenas na VPS aprovada. Certificar que o serviço usa `EnvironmentFile=/etc/mivote-beta/beta.env` e bind Daphne loopback. Testar `nginx -t` na VPS antes de ativar o site e obter certificado válido para o hostname. Só então abrir DNS/80/443 conforme plano aprovado.
6. Criar apresentadores convidados com `manage.py invite_beta_presenter --email convidado@exemplo... --settings=config.settings.beta`. O comando exige banco Beta, solicita senha interativamente e envia confirmação de e-mail. O convidado confirma o endereço antes de receber workspace. A entrada por PIN/link continua pública para participantes.

O operador deve carregar o arquivo Beta no shell de forma protegida (`set -a; source /etc/mivote-beta/beta.env; set +a`) antes dos comandos Django manuais. Nunca usar `set -x`, colar senhas no histórico ou imprimir variáveis. A instalação do catálogo mínimo e a criação de superusuário administrativo devem ser feitas **somente** no banco Beta validado; superusuário não representa cliente comum. Revisar autorização CEO antes de dar acesso ao painel.

### Comandos de referência para o administrador da nova VPS

Executar somente após aprovação de implantação; conferir cada path/versão na máquina nova. Estes comandos não foram executados nesta missão:

```bash
sudo adduser --system --group --home /srv/mivote-beta mivote-beta
sudo install -d -o mivote-beta -g mivote-beta -m 750 /srv/mivote-beta /etc/mivote-beta
sudo -u postgres psql
```

No prompt `psql` da **nova** instância:

```sql
CREATE ROLE mivote_beta_user LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
\password mivote_beta_user
CREATE DATABASE mivote_beta_db OWNER mivote_beta_user;
REVOKE CONNECT ON DATABASE mivote_beta_db FROM PUBLIC;
GRANT CONNECT ON DATABASE mivote_beta_db TO mivote_beta_user;
\q
```

Depois de colocar o release aprovado em `/srv/mivote-beta/current`, preparar arquivos de configuração fora do Git, revisar senha Redis e certificado, e executar como usuário de serviço:

```bash
cd /srv/mivote-beta/current
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
set -a; source /etc/mivote-beta/beta.env; set +a
./scripts/beta-preflight.sh
.venv/bin/python manage.py migrate --plan --settings=config.settings.beta
.venv/bin/python manage.py migrate --settings=config.settings.beta
.venv/bin/python manage.py init_plans --settings=config.settings.beta
.venv/bin/python manage.py collectstatic --noinput --settings=config.settings.beta
.venv/bin/python manage.py invite_beta_presenter --email convidado@example.invalid --settings=config.settings.beta
```

Substituir o e-mail fictício por endereço de convidado consentido; a senha é solicitada sem eco e a verificação é enviada por SMTP. Para releases posteriores, criar backup **antes** do `migrate`:

```bash
umask 077
mkdir -p /srv/mivote-beta/backups
PGPASSWORD="$MIVOTE_BETA_DB_PASSWORD" pg_dump -h 127.0.0.1 -U mivote_beta_user -d mivote_beta_db -Fc -f "/srv/mivote-beta/backups/pre-release-$(date -u +%Y%m%dT%H%M%SZ).dump"
```

Para a primeira instalação, a ativação de unidades Nginx/Systemd e a emissão de certificado requerem revisão administrativa na VPS. Não copiar os modelos sem conferir paths, porta, ownership, configuração de TLS e política de firewall.

## Backup, restauração e rollback

- Antes de migrar, usar `pg_dump -Fc` do banco Beta para arquivo com modo 600, hash e cópia externa cifrada. Verificar que o dump é legível. Agendar backups e testar restauração em **outro banco isolado**, nunca sobre o banco ativo como primeiro ensaio.
- Para rollback de código, manter release anterior e trocar o apontamento `current` apenas em janela autorizada; reiniciar somente unidades Beta. Migração de esquema pode não ser reversível automaticamente: verificar o plano de reversão por migration e restaurar backup em banco novo se necessário. Reconciliar votos recebidos entre backup e corte antes de voltar tráfego.
- Não executar `flush`, `reset`, `dropdb` ou `pg_restore --clean` no banco Beta ativo por rotina. Restaurar dados exige autorização específica e plano de perda de dados/rollback.

## Roteiro automatizado e manual

Local, sem banco persistente: `DJANGO_SETTINGS_MODULE=config.settings.test .venv/bin/python manage.py test tests.test_beta_journey tests.test_beta_safety tests.test_live_websocket tests.test_smartflow`. O roteiro cria apresentação/sessão no SQLite em memória, registra três identidades independentes, votos, resultados, prazo, encerramento, novo login e bloqueio entre tenants. Autorização WebSocket, rota e Origin são testes isolados, **não handshake real**.

Redis temporário, somente quando autorizado em ambiente isolado: `./scripts/test-redis-isolated.sh`. O teste opt-in ignorado por padrão exige `MIVOTE_RUN_REDIS_INTEGRATION=1`, `MIVOTE_REDIS_TEST_ISOLATED=1` e `MIVOTE_REDIS_TEST_URL` em loopback. O script prepara essas variáveis, testa distribuição inclusive entre processos e encerra a instância própria. Ele não usa Redis de produção.

Na VPS Beta, após implantação: verificar `https://<host>/health/`, landing, login convidado, estáticos CSS/JS e criação de apresentação. Abrir uma sessão com SmartFlow e três participantes independentes. Em cada navegador, confirmar PIN/QR, lobby, elegibilidade 3/3, voto único, avanço, resultados e encerramento. Com um cookie de sessão de teste, executar `scripts/ws-handshake-probe.py wss://<host>/ws/participant/<uuid>/` e repetir para apresentador em `/ws/live/<uuid>/presenter/`; o probe solicita o cookie sem eco. Testar Origin inválida, sessão revogada, tenant cruzado, reinício Daphne/Redis, fallback HTTP e reentrada sem perda de voto. O probe não deve ser usado com cookies reais de usuários finais.

**Celulares reais:** testar três aparelhos em redes distintas; câmera/QR até URL HTTPS correta; login apenas no aparelho do apresentador; participante sem conta; tela bloqueada/retorno, Wi-Fi ↔ dados móveis, perda de conexão, voto duplicado, entrada tardia, zero elegíveis, reconexão WSS e fallback HTTP. Conferir ausência de conteúdo misto, cookies seguros, foco/legibilidade, participação e resultados autorizados. Não anunciar Beta pública até concluir estes gates e a revisão de integridade da VPS.

## Limitações atuais

Não houve homologação de handshake ASGI real, Redis dedicado, SMTP, TLS, Nginx, Cloudflare, PostgreSQL Beta nem restauração nesta missão. A tentativa local de executar o Redis temporário falhou antes da inicialização: a sandbox recusou a criação de socket loopback (`PermissionError: Operation not permitted`). Nenhuma instância Redis foi iniciada e o teste opt-in permanece pendente. A configuração de limite de conexões/participantes precisa de ensaio de carga; rate limiting por IP só é compartilhado quando cache Redis Beta está operacional. O timer foi preparado como unidade, mas não instalado ou iniciado. A compatibilidade com proxy/Cloudflare depende da configuração real de Upgrade, Host e TLS, a validar após implantação em ambiente confiável.
