# Demonstração temporária MiVote — pacote preparado

> Missão 12.2: consultar `OPERATIONS.md` e `OBSERVABILITY.md`. `scripts/deploy-demo.sh --plan --release SHA40` é somente leitura. `--apply` exige manutenção HTTP 503, parada dos escritores, backup comprovado e restauração com role/DB descartáveis; bloqueia mudanças de requirements. Foi validado apenas por simulação e permanece proibido no servidor atual até infraestrutura íntegra e homologação real. A migration `core.0001_initial` cria o heartbeat do executor. Nenhuma implantação ocorreu nesta missão.

**Estado:** somente arquivos preparados em `/var/www/mivote_dev`. Nenhum banco, serviço, Nginx, Cloudflare, porta ou diretório `/var/www/mivote_demo` foi alterado nesta missão. A demonstração é **exclusiva do proprietário**. A integridade conhecida das permissões do Ubuntu impede liberar o ambiente atual a clientes ou terceiros.

O acesso futuro de convidados exclusivamente por PIN/QR requer as exceções de caminho e os gates descritos em `PARTICIPANT_ACCESS.md`. **Não aplicar essas exceções ao Cloudflare Access atual** nem liberar terceiros no servidor presente.

## Identidade e isolamento

| Recurso | Valor exigido |
| --- | --- |
| Checkout | `/var/www/mivote_demo`, branch `mivote-3.0-django`, release aprovado |
| Settings | `config.settings.demo`, `DEBUG=False` |
| PostgreSQL | `mivote_demo_db` / `mivote_demo_user` em `127.0.0.1:5432` |
| Redis | instância exclusiva autenticada em `127.0.0.1:6381`, nunca 6379 |
| ASGI | Daphne em `127.0.0.1:8083` |
| Nginx de origem | proposta em `127.0.0.1:8084` |
| Host externo | `https://mivote.miroutepe.com.br` via Cloudflare Access/Tunnel existente |

As settings exigem segredo, senha PostgreSQL e URL Redis com prefixo `MIVOTE_DEMO_`; ignoram o destino PostgreSQL genérico. O comando `create_demo_presenter` confere **configuração e conexão real** (`current_database`, `current_user`, endereço e porta do servidor) antes de consultar usuários, pedir senha ou escrever. Só cria `demo@mivote.invalid`, conta comum com e-mail verificado para demonstração, workspace pessoal e plano Free. É idempotente; não altera política de verificação de outros ambientes. Cadastro público e Google estão fechados; participantes podem entrar por PIN depois de ultrapassar a política Cloudflare Access vigente.

## Implantação futura pelo proprietário, em ordem

1. Registrar o estado atual: configuração e rota do Tunnel, vhost Nginx ativo, serviço e checkout antigos, resposta HTTP 403 da origem direta e backup/restauração testados. Identificar proprietário e permissões dos arquivos; **interromper** se o host ou as portas 6381/8083/8084 já pertencerem a outro serviço. Não substituir a instância Beta caso ela use 6381.
2. Em janela aprovada, preparar **novo** usuário do sistema `mivote-demo`, checkout independente `/var/www/mivote_demo` no release aprovado e `.venv` próprio. Não copiar `.env`, banco, sessões, Redis nem mídia de DEV/Beta/produção. Instalar as dependências do repositório no venv da demo.
3. Criar role PostgreSQL exclusiva sem superuser/createdb/createrole e banco novo `mivote_demo_db` de propriedade dela. Definir senha interativamente fora do Git; negar à role acesso aos bancos existentes. Conferir `pg_hba.conf` e privilégios efetivos antes de executar migrations. O operador deverá confirmar que a verificação de conexão do preflight passa.
4. Preparar `/etc/mivote-demo/redis.conf` a partir de `deploy/demo/redis.conf.example`, substituindo senha fora do Git e restringindo permissões a 600. Reservar porta 6381 **somente se estiver livre**; não compartilhar uma instância Beta. Se ocupada, parar e revisar a topologia em vez de reutilizá-la.
5. Criar `/etc/mivote-demo/demo.env` a partir de `deploy/demo/demo.env.example`, modo 600 e sem symlink. Gerar `MIVOTE_DEMO_SECRET_KEY` uma única vez e guardá-la de forma persistente. Usar segredos distintos de todos os outros ambientes. Nunca enviar o arquivo ou seu conteúdo para Git, logs ou suporte.
6. Após Redis e PostgreSQL exclusivos estarem disponíveis, executar `cd /var/www/mivote_demo` e `bash scripts/demo-preflight.sh`. O script só consulta banco e Redis; interrompe caso settings, branch, arquivo de ambiente, conexão ou segurança estejam incorretos. Não fornece autorização para contornar erros.
7. Somente após o preflight, executar no checkout demo, com o ambiente carregado de `/etc/mivote-demo/demo.env`: `.venv/bin/python manage.py migrate --settings=config.settings.demo`, `.venv/bin/python manage.py init_plans --settings=config.settings.demo`, `.venv/bin/python manage.py collectstatic --noinput --settings=config.settings.demo` e `.venv/bin/python manage.py create_demo_presenter --settings=config.settings.demo`. O último comando pede senha interativamente. Antes da instalação, validar que o comando de migrations aponta exclusivamente para `mivote_demo_db`.
8. Avaliar e adaptar os modelos `deploy/demo/mivote-demo-*.service`, timer e `nginx.conf.example` à topologia real. O vhost proposto só escuta loopback; preservar o 403 na interface de rede e a política Access do Tunnel. O Nginx deve encaminhar Upgrade para WebSocket e `X-Forwarded-Proto: https` somente do proxy confiável. Testar configuração antes de qualquer ativação. Não ativar o modelo ao lado de um vhost conflitante.
9. Só então, em janela de corte, apontar o Tunnel existente para o novo upstream de loopback. Verificar fora da sessão Access que o aplicativo não abre; com a conta do proprietário, validar login, estáticos, WSS, PIN/QR, três participantes fictícios, votos, SmartFlow e processamento de deadlines. Confirmar novamente que acesso direto à origem permanece 403. Não interpretar o fallback HTTP como homologação WSS.

Comandos de aplicação, **somente depois de o operador criar o banco/Redis e o arquivo de ambiente exclusivos**, no checkout demo:

```bash
cd /var/www/mivote_demo
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
set -a
source /etc/mivote-demo/demo.env
set +a
bash scripts/demo-preflight.sh
.venv/bin/python manage.py migrate --plan --settings=config.settings.demo
.venv/bin/python manage.py migrate --settings=config.settings.demo
.venv/bin/python manage.py init_plans --settings=config.settings.demo
.venv/bin/python manage.py collectstatic --noinput --settings=config.settings.demo
.venv/bin/python manage.py create_demo_presenter --settings=config.settings.demo
```

Os comandos administrativos de criação da role, das unidades e da troca de upstream dependem da inspeção da configuração existente e da janela de implantação; não há comando seguro universal para executá-los neste servidor sem essa inspeção. A senha do banco deve ser definida no prompt protegido do PostgreSQL, e o segredo Redis deve ser configurado fora do repositório. Nunca usar `set -x`.

Os modelos não instalam serviços nem alteram a configuração atual. A porta 6381 coincide com a proposta Beta antiga; **exclusividade real deve ser comprovada** antes de qualquer uso. Cloudflare Access pode bloquear também a entrada de participantes anônimos; nesta fase restrita ao proprietário, não ampliar a política para convidados. Em futura infraestrutura confiável, a política de acesso precisará permitir convidados apenas nas rotas necessárias sem abrir a área do apresentador.

## Verificações de aceitação

- `check --deploy` sem erro crítico; HTTPS, cookies seguros, CSRF, host e origem WebSocket corretos.
- Contas públicas e Google indisponíveis; `demo@mivote.invalid` é usuário comum e único, e-mail verificado, tenant pessoal Free.
- Dados de apresentação, sessão e voto persistem após reinício; outro tenant não acessa seus objetos.
- Socket WSS conecta e transmite eventos; modo HTTP permanece fallback. Redis 6381 requer senha e não é compartilhado.
- Timer `process_live_deadlines` processa prazo vencido sem duplicar transições.
- Requisição direta ao IP de origem continua 403; Access bloqueia usuário não autorizado. Usar navegador sem sessão Access para verificar.

## Rollback da instalação antiga

Antes do corte, conservar cópias verificadas da configuração antiga e registrar o upstream/serviço atuais. Se a demonstração falhar, restaurar o destino anterior do Tunnel e o vhost anterior, verificar a configuração Nginx, reiniciar/recarregar **somente os componentes afetados** em janela autorizada e confirmar as páginas e o 403 direto. Depois parar apenas as unidades `mivote-demo-*`; preservar o banco e Redis demo para diagnóstico até decisão específica de descarte. Não remover, migrar nem restaurar por cima do banco antigo. O rollback de schema demo deve ser planejado por migration ou restauração em banco novo; o corte de tráfego é independente.

## Bloqueadores atuais

- Permissões do Ubuntu sem integridade confiável: veda usuários externos e dados reais.
- Sem confirmação independente de porta 6381 livre e de isolamento Redis/Beta; sem inspeção do Nginx/Tunnel ativos nesta missão.
- Sem homologação real de Cloudflare Access, WSS, temporizador, backup/restauração e acesso direto à origem após o corte.
- O arquivo de ambiente e segredos não existem neste checkout por design; a implantação depende da preparação pelo proprietário em janela própria.
