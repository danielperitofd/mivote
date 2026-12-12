# Operações e recuperação

Este é um procedimento para implantação futura em janela autorizada. Nenhum comando foi executado contra DEMO nesta missão. O servidor Ubuntu atual tem problemas conhecidos de integridade das permissões e não está aprovado para clientes reais.

## Ambientes e gates

DEV `/var/www/mivote_dev`, DEMO `/var/www/mivote_demo` e a instalação antiga são independentes. Antes de qualquer atualização: confirmar host, usuário, branch, SHA completo aprovado, checkout limpo, banco/role e Redis exclusivos, backup e espaço disponível, estado do Tunnel e política de acesso. O preflight existente valida a identidade da conexão PostgreSQL e Redis DEMO. Nunca reutilizar Redis 6379 ou banco de outro ambiente.

`./scripts/deploy-demo.sh --plan --release SHA40` valida o formato e a existência do commit no DEV, sem escrever. `--apply` exige o SHA completo digitado novamente, usuário `mivote-demo`, lock exclusivo **antes** de validar o estado mutável, checkout limpo e preflight. O pipeline foi testado apenas com substitutos e diretórios temporários. **Não executá-lo no Ubuntu atual:** a integridade de permissões conhecida não permite confiar no helper, nas unidades nem na fronteira Nginx.

## Preparação administrativa em host confiável

O proprietário deve revisar `deploy/demo/mivote-demo-admin.sh` e instalar **uma cópia protegida**, pertencente a root e não editável pelo usuário de serviço, em `/usr/local/libexec/mivote-demo-admin` (modo 0750). Revisar cuidadosamente a política sudo para permitir ao usuário `mivote-demo` **somente** esse caminho com os argumentos literais `enter`, `quiesce`, `assert-quiesced`, `exit`, `restart`, `restore-create` e `restore-drop`; não usar curingas nem conceder shell/root genérico. O helper não recebe caminhos, unidades, banco ou comandos arbitrários. Ele verifica propriedade/modo das unidades, suspende o timer, aguarda a parada do executor e para Daphne. O marcador persistente `/var/lib/mivote-demo-admin/maintenance` deve ser servido como HTTP 503 pelo proxy mesmo após reinicialização do host. A parada de Daphne encerra também WebSockets anteriores antes do backup final.

Modelo de política **para revisão do administrador**, em arquivo root-owned sob `/etc/sudoers.d/` validado com `visudo -cf` antes de instalar:

```text
mivote-demo ALL=(root) NOPASSWD: /usr/local/libexec/mivote-demo-admin enter, /usr/local/libexec/mivote-demo-admin quiesce, /usr/local/libexec/mivote-demo-admin assert-quiesced, /usr/local/libexec/mivote-demo-admin exit, /usr/local/libexec/mivote-demo-admin restart, /usr/local/libexec/mivote-demo-admin restore-create, /usr/local/libexec/mivote-demo-admin restore-drop
```

Não habilitar `SETENV`, `sudo` genérico nem argumentos adicionais. Confirmar que todos os diretórios pais do helper e das unidades systemd são root-owned e sem escrita por grupo/outros. O helper rejeita drop-ins não revisados. A instalação desse arquivo, do helper e da regra Nginx **não** faz parte de `--apply`; são pré-condições administrativas feitas em janela própria num host confiável.

Preparar `/var/lib/mivote-demo/backups` com dono `mivote-demo` e modo 0700, espaço suficiente e retenção definida. Instalar e validar a regra de manutenção de `deploy/demo/nginx.conf.example` em janela separada; o marcador deve responder 503 antes de proxy e estáticos. Confirmar que só Daphne e o executor conhecido escrevem no banco durante a janela; outros workers precisam entrar no helper antes de liberar `--apply`. Verificar que a role `mivote_demo_user` não tem acesso a outros bancos. Confirmar `pg_dump`, `pg_restore`, `tar`, Git e o venv. O checkout deve ser propriedade do usuário de serviço sem escrita por grupo/outros. A fonte DEV deve conter o SHA aprovado; o script transfere exatamente esse objeto Git e exige avanço fast-forward. Resolver acesso Git entre usuários com permissões restritas e configuração local específica de `safe.directory` quando necessária; nunca desabilitar a checagem globalmente.

Criar previamente a role `mivote_demo_restore_user` sem privilégios globais, com senha exclusiva em `MIVOTE_DEMO_RESTORE_DB_PASSWORD`, e garantir que não possa conectar-se a `mivote_demo_db`. O helper cria `mivote_demo_restore_test` apenas se não existir, revoga `PUBLIC` e registra o OID em marcador root-owned. Ele só elimina o banco se nome, proprietário e OID coincidirem com o marcador da execução atual. A aplicação confirma a conexão da role descartável ao banco temporário e a **negação** de conexão ao banco DEMO; se `pg_hba.conf` não permitir a conexão isolada, falha sem alterar suas regras. `config.settings.demo_restore` usa somente esse banco, essa role e cache/channel layer em memória. Não reutilizar Redis ativo na migração candidata.

O script lê `/etc/mivote-demo/demo.env` apenas em `--apply`, exigindo arquivo regular sem permissões para grupo/outros. O parser interpreta literalmente tudo após `=`, preservando espaços, aspas e barras invertidas; não usa `eval` ou `source`. Não usar sintaxe shell (`export`, interpolação, aspas como delimitadores). O preflight usa o ambiente já validado. `--apply` permanece estritamente proibido no servidor atual.

Sequência futura de uso após instalação e validação independente dos pré-requisitos:

```bash
cd /var/www/mivote_dev
./scripts/deploy-demo.sh --plan --release SHA_COMPLETO_APROVADO
./scripts/deploy-demo.sh --apply --release SHA_COMPLETO_APROVADO
```

O segundo comando pede o SHA novamente e deve ser iniciado pelo usuário de serviço em uma sessão com permissão apenas para as sete ações fixas do helper. Nunca executar o checkout DEV como root.

## Pipeline automático preparado

Sob lock, o processo executa: validação/revalidação do checkout; preflight; transferência de SHA; marcador de manutenção e prova HTTP 503 pelo proxy sem aceitar redirects; parada e prova de inatividade do timer, executor e Daphne; dump `pg_dump -Fc`, listagem `pg_restore -l`, SHA256 e cópia verificada dos estáticos; plano real de migrations do release candidato; restauração e `migrate` no banco descartável quando há migrations; `git merge --ff-only`; `check --deploy`, migrations reais pendentes, `init_plans` apenas quando o código do catálogo mudou, `collectstatic`; reinício das unidades DEMO; espera global de até 90 s por readiness, liveness e página principal; presença do CSS essencial; saída de manutenção, prova HTTP do CSS e registro do release. Probes loopback ignoram proxies do ambiente. O backup, manifesto e log JSON com nomes de etapas, sem segredos, permanecem em `/var/lib/mivote-demo/backups`.

**Atualizações de `requirements.txt` estão bloqueadas:** o venv ativo não pode ser alterado com rollback comprovado nesta arquitetura. Preparar ativação de venv por release em missão separada antes de liberar esse tipo de atualização. O bloqueio ocorre antes da manutenção ou do backup.

O teste de restauração usa `config.settings.demo_restore` com banco/role exclusivos, flag explícita e Redis em memória. A criação/remoção desse banco requer o helper protegido e marcador de OID. Nenhum banco preexistente é excluído. Antes do primeiro uso, homologar o isolamento e a restauração num host descartável; a simulação local não substitui essa prova.

## Sequência manual controlada

1. Registrar SHA atual, configuração ativa, serviços DEMO, status HTTP, WSS e rota de origem. Confirmar que o release é descendente fast-forward e diff de migrations.
2. Bloquear implantações simultâneas, executar `scripts/demo-preflight.sh`, registrar resultado sem segredos.
3. Fazer dump PostgreSQL DEMO com `pg_dump -Fc` em diretório protegido, validar o arquivo com `pg_restore -l` e checksum. Se há migrations, restaurar em **banco temporário isolado**, executar a migration candidata e testes de integridade ali. Não restaurar sobre banco vivo.
4. Transferir release de origem confiável, verificar SHA completo e plano efetivo de migrations. Releases com alteração de requirements exigem projeto separado de venv por release e ficam bloqueados neste pipeline. Para release compatível, avançar com `git merge --ff-only SHA`, aplicar migrations autorizadas e `collectstatic --noinput`.
5. Reiniciar somente Daphne/worker DEMO em janela aprovada e apenas se a mudança exigir. Não alterar Nginx/Tunnel automaticamente. Verificar `/health/`, `/health/ready/`, estático, login, WSS, ingresso por PIN, voto e deadline. Registrar SHA, migration aplicada, checksum de backup e resultado.

## Falhas e rollback

O rollback automático exige **backup completo e verificado**, mudança efetiva de código/estáticos e nenhuma operação potencialmente modificadora do banco. Falha em `pg_dump` ou cópia parcial deixa estáticos atuais intactos. A restauração de estáticos é preparada e conferida em diretório temporário; o conjunto falho é preservado antes da troca. O código retorna ao SHA anterior somente depois da conferência do backup. A manutenção permanece ativa até revisão humana. Antes de `migrate` ou `init_plans`, o estado já passa a **banco potencialmente alterado**: após isso não há rollback automático de código ou banco, inclusive se `collectstatic`, serviço ou readiness falharem. Jamais restaurar dump sobre votos novos. Conservar dump, checksum, estáticos falhos e log protegido; avaliar migration reversível, patch compatível ou restauração **em novo banco**. Verificar `git rev-parse HEAD`, `showmigrations`, logs, `/health/ready/`, estáticos e votos antes de liberar manutenção por ação administrativa autorizada.

## Autenticação e fronteiras

PROD exige chave, banco, Redis e SMTP exclusivos, HTTPS/WSS e hosts/origens explícitos. `deploy/production/prod.env.example` lista parâmetros fictícios. Allauth mantém verificação de e-mail, recuperação e onboarding; Google só deve ser habilitado quando credenciais e domínio autorizado forem fornecidos. Cadastro público permanece fechado. Participantes têm rotas PIN/QR sem conta Django, mas passam pela identidade anônima da sessão e proteções HTTP/WebSocket; apresentador/editor/relatórios privados e CEO exigem autorização backend. Ver `PARTICIPANT_ACCESS.md` para a lista de caminhos; nenhuma política Cloudflare foi alterada aqui.
