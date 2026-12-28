# Atualização controlada do Preview privado

**Estado:** procedimento preparado no checkout DEV e testado com substitutos locais. Não foi executado contra PostgreSQL, Redis, systemd, Nginx ou Cloudflare ativos. O servidor atual continua sendo somente homologação temporária, com limitações conhecidas de integridade e isolamento.

## Separação dos checkouts e bootstrap

O checkout de trabalho do Codex é `/home/danielgusdev/mivote-work`; `/var/www/mivote_dev` permanece o checkout **publicado** do Preview. Alterações são testadas no checkout de trabalho, aprovadas, commitadas e publicadas no GitHub antes de o operador atualizar o checkout publicado. O script de implantação roda exclusivamente em `/var/www/mivote_dev`; não transfere alterações não versionadas nem usa o checkout de trabalho como origem.

O SHA efetivamente implantado é registrado em `.preview-local/deployed-release.json` (modo 600), com gravação atômica somente após os serviços, o bloqueio JWT e o heartbeat serem validados. HEAD e release ativo são conceitos distintos. O modo `--plan` mostra ambos; `--apply` recusa operar se divergirem ou se o registro não existir.

Na instalação já existente, **antes do primeiro `--apply`**, um operador deverá levantar o SHA que de fato está rodando por evidência independente (registro do último deploy, processo/artefato e homologação). O script não consegue inferir o código já carregado por Daphne a partir do HEAD. Após publicar a automação no GitHub e disponibilizá-la no checkout publicado por procedimento manual autorizado, executar:

```bash
./scripts/deploy-preview.sh --plan
./scripts/deploy-preview.sh --bootstrap SHA_ATIVO_COMPLETO --confirm-active SHA_ATIVO_COMPLETO
./scripts/deploy-preview.sh --plan
```

`--bootstrap` não reinicia serviços nem modifica banco ou código; valida checkout, commit ancestral, banco, Redis, Django, unidades, JWT e heartbeat operacional antes de criar o registro. Exige confirmação explícita do mesmo SHA e nunca sobrescreve um registro existente. Se o processo ativo usar SHA anterior ao HEAD, o registro mostrará essa divergência e `--apply` ficará bloqueado. Em janela de manutenção autorizada, alinhar processo e checkout por procedimento manual verificado, validar novamente e só então prosseguir; não editar o JSON para forçar alinhamento. Nenhum HEAD é presumido como release ativo.

## Interface

```bash
cd /var/www/mivote_dev
./scripts/deploy-preview.sh --plan
./scripts/deploy-preview.sh --apply SHA_COMPLETO_DE_40_CARACTERES
```

`--plan` é o padrão e não faz fetch, backup, parada ou alteração. Exibe HEAD e o ref remoto **já conhecido localmente**; ele pode estar defasado. `--apply` exige SHA completo de commit na branch `origin/mivote-3.0-django`, após `git fetch` da origem `danielperitofd/mivote`. O checkout deve estar limpo e na branch `mivote-3.0-django`, e o destino precisa ser descendente fast-forward do HEAD atual. O script não executa `git reset --hard`, `git clean`, sudo ou comandos em outros projetos.

## Proteções e sequência de aplicação

1. Obtém lock exclusivo em `.preview-local/deploy.lock` e revalida branch, HEAD, checkout e origem GitHub sob lock. O arquivo de lock e os backups ficam em diretório ignorado pelo Git.
   Também verifica que o registro do SHA ativo corresponde ao HEAD antes de qualquer fetch ou parada.
2. Descobre `EnvironmentFile=` por `systemctl --user cat mivote-preview-daphne.service`; aceita exatamente um arquivo regular `preview.env` sob `.preview-local/`, sem symlink, com propriedade do usuário atual e sem permissões para grupo/outros. O diretório `setup.*` **não** está fixado no código. O parser não executa conteúdo do arquivo e importa apenas as variáveis necessárias. Senhas não aparecem nos logs.
3. Bloqueia release com alteração de `requirements.txt` ou de qualquer migration versionada. Também executa `migrate --check` contra o estado efetivo do banco, antes e depois do fast-forward. Atualizações de schema/dependências exigem procedimento separado aprovado e backup/restauração homologados.
   Mudanças nas configurações operacionais do Preview e nos próprios scripts de implantação também são bloqueadas para revisão e instalação separadas. Antes do fast-forward, cada caminho novo do release é comparado com arquivos locais ignorados, inclusive symlinks; colisões e caminhos privados versionados são recusados.
4. Confirma identidade real da conexão PostgreSQL (`mivote_dev_db`, `mivote_dev_user`, loopback 5432), Redis exclusivo 6382, Django check, unidades Preview ativas e resposta 403 sem JWT nos dois hosts. Não executa migrations.
5. Para, nesta ordem, timer de deadlines, executor, Daphne e Nginx **de usuário**. Verifica inatividade antes do backup. O Redis permanece ativo. WebSockets existentes terminam com Daphne. Não toca na porta 8096 do UtilitsX; o Preview usa Daphne 8098 conforme a unidade ativa e Nginx 8097.
   A parada só é confirmada se `ActiveState=inactive`, `MainPID=0` e `ControlPID=0` para todas as quatro unidades. O mesmo requisito vale antes de qualquer restauração de código ou estáticos.
6. Produz `pg_dump -Fc` com role DEV, confirma tamanho e listagem por `pg_restore --list`, calcula SHA256 e copia/verifica os estáticos. Backup incompleto nunca autoriza rollback destrutivo. O banco não é restaurado automaticamente.
7. Avança por `git merge --ff-only SHA`, verifica HEAD, Django check e migrations novamente, e executa `collectstatic` no diretório `.preview-staticfiles`. Os arquivos ignorados `.preview-local/` são preservados.
8. Reinicia somente Nginx, Daphne e timer do Preview. Aguarda até 90 segundos pela identidade PostgreSQL, Redis, readiness e heartbeat real do executor SmartFlow. Também exige HTTP 403 sem JWT em `/` e `/health/` dos dois hosts no proxy loopback, sem seguir redirecionamentos ou usar proxy de ambiente.
   Confirma explicitamente as quatro unidades necessárias ativas e exige `last_deadline_success_at` posterior ao início do reinício. Heartbeat antigo ainda dentro do TTL não basta. Após sucesso, substitui atomicamente o registro do release ativo.
9. Em falha antes de código/estáticos, tenta reativar o release antigo. Em falha depois de alteração, somente com backup estático verificado e sem mudança de schema, confirma novamente a parada das unidades, restaura estáticos em diretório temporário, move HEAD/índice/árvore para o commit anterior sem `reset --hard`, reinicia e valida o release antigo. Se a parada ou a validação falhar, não restaura arquivos de modo inseguro e requer recuperação manual. Preserva dump, evidências e o registro do SHA anterior. **Nunca** restaura o banco ativo automaticamente. SIGTERM/SIGINT seguem a mesma via de recuperação; SIGKILL ou queda do host exigem inspeção manual.

## Recuperação manual e limites do rollback

Se o merge falhar ou for interrompido, a automação só reativa o release antigo depois de confirmar branch e HEAD esperados, índice e árvore limpos e ausência de merge, rebase, cherry-pick, revert ou sequencer pendente. Caso qualquer verificação falhe, mantenha os escritores Preview parados. Sob janela de manutenção autorizada, registre `git status --porcelain=v1`, `git rev-parse HEAD`, o estado dos arquivos de operação em `.git`, o SHA do registro e o estado das quatro unidades. Preserve backup, `events.jsonl` e arquivos estáticos `.failed-*`. Um operador deve identificar e resolver a operação Git pendente, reconciliar HEAD, índice, árvore e registro e confirmar a versão efetivamente carregada pelos processos antes de religar serviços. Não use `git reset --hard`, `git clean` ou edite o registro para ocultar divergência.

Uma falha ao publicar `deployed-release.json` pode ocorrer antes ou depois de `os.replace`, inclusive no fsync do diretório. Se o registro apontar para o novo SHA, estiver ilegível ou não for possível confirmar seu estado, o código **não** sofre rollback automático: preserve evidências e reconcilie manualmente código, registro e serviços. Rollback automático só é permitido quando o registro ainda aponta comprovadamente para o SHA anterior, o Git está íntegro, o backup estático é válido e todos os escritores estão comprovadamente parados. O fsync do diretório pode falhar mesmo após a substituição visível; o estado de durabilidade após queda do host requer inspeção manual.

Se a validação do release antigo falhar, a automação tenta parar novamente as quatro unidades e confere `ActiveState`, `MainPID` e `ControlPID`. Uma falha de parada ou de confirmação é reportada como estado indeterminado, nunca como serviços parados. Investigue as unidades antes de qualquer restauração ou nova tentativa. O dump do banco é evidência e proteção para recuperação supervisionada; não há restauração automática do PostgreSQL. SIGKILL, falha do host, corrupção de arquivos e indisponibilidade do barramento systemd exigem recuperação manual.

## Condições antes do primeiro uso

- O operador deve confirmar que as unidades de usuário instaladas correspondem à instalação atual e que o processo possui permissão para controlá-las. `systemctl --user` não pôde ser inspecionado na sandbox desta missão.
- Confirmar que o `EnvironmentFile` instalado é legível pelo mesmo usuário que executará o script e que a sintaxe literal dele é compatível com o parser seguro. O script não revela os valores.
- Confirmar espaço e retenção para backups em `.preview-local/deploy-backups/`, permissões dos estáticos, integridade do host e recuperação testada. O script não substitui o procedimento completo para migrations ou alteração de dependências.
- A proteção Cloudflare Access e o validador JWT da aplicação devem permanecer ativos. O teste de 403 é feito no Nginx loopback; a autenticação HTTPS/WSS externa exige homologação separada. Cadastro público, Google OAuth, Stripe e PIX continuam desabilitados pelos settings Preview.

## Homologação posterior, em janela autorizada

1. Publicar e aprovar um commit **sem** requirements ou migrations novas; obter seu SHA completo no GitHub.
2. Com checkout limpo, rodar `--plan`. Conferir branch/HEAD e política de backup. Registrar estado das unidades e capacidade de recuperação antes de `--apply`.
3. Rodar `--apply SHA40` pelo usuário que possui as unidades systemd de usuário; acompanhar somente resumo de etapas e, em caso de falha, inspecionar `.preview-local/deploy-backups/.../events.jsonl`, checksum, `git status` e unidades. Não imprimir `preview.env`.
4. Após sucesso, testar ambos os domínios com o Access do proprietário: login, CEO autorizado, WSS, ingresso, voto, SmartFlow, deadline, estáticos e bloqueio sem JWT. Confirmar que DEMO e UtilitsX seguem intactos.

**Limites da validação nesta missão:** testes unitários usam diretórios temporários e comandos substitutos. Não provam operação do barramento systemd de usuário, pg_dump real, WebSocket/Tunnel ou recuperação em host com problemas de permissões. Essas etapas exigem homologação operacional antes de confiar na automação.

**Resultado da validação isolada da Missão 18.6.2:** com `config.settings.test` e banco SQLite de testes em memória, foram executados 266 testes Django: 254 aprovados, 12 ignorados por exigirem PostgreSQL ou Redis isolados e zero falhas. O teste JavaScript existente passou; `makemigrations --check --dry-run` não encontrou migrations pendentes. A homologação operacional real permanece pendente e requer autorização e janela próprias.
