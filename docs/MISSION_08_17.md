# Missão 08.17 — ciclo de votação e estabilidade do socket

## Causa comprovada no código

Antes da correção, o consumer chamava `presence_changed()` em toda conexão e desconexão. Essa função bloqueava `LiveSession`, incrementava `revision` e publicava evento para todos os grupos. O navegador comparava a revisão recebida com a revisão renderizada e chamava `location.reload()`; o reload fechava o socket e produzia nova alteração de presença. A sequência explica o padrão observado pelo proprietário `WSCONNECTING → WSCONNECT → WSDISCONNECT` em menos de um segundo e pode impedir a presença estável antes da abertura da pergunta. Quando a pergunta abre sem essa presença, o participante não integra o conjunto elegível e vê “Aguarde a próxima pergunta”. A cadeia é comprovada pela leitura das chamadas; o motivo preciso de cada fechamento nos logs externos ainda requer correlação no ambiente de demonstração, que não foi acessado.

O limitador anterior também usava apenas `scope['client']` com 30 conexões/minuto. Atrás do proxy, o peer pode ser `127.0.0.1`, agrupando convidados. O ingresso por PIN tinha limite de oito tentativas por `REMOTE_ADDR`, igualmente sujeito a agrupamento.

## Correção

- `revision` passa a representar somente mudanças estruturais: configuração, abertura/fechamento de pergunta, resultados, avanço e fim. Presença, ingresso e contagem de votos sem avanço produzem eventos transitórios sem revisão e sem escrita em `LiveSession`.
- Eventos transitórios de presença e ingresso chegam apenas ao grupo do apresentador; contagem de votos também alcança o telão. O cliente consulta o endpoint de status e atualiza os indicadores visíveis sem recarregar a página. Mudança estrutural ainda recarrega uma vez para renderizar a pergunta correta.
- Handshake aplica um limite amplo por peer ASGI e um limite menor por identidade autorizada. O ingresso por PIN aplica limite por navegador e um limite amplo por peer. Nenhum cabeçalho de IP encaminhado é aceito como identidade confiável. Cache compartilhado Redis é necessário em implantação com múltiplos processos.
- Identidade anônima, sessão Django, CSRF, autorização do apresentador por tenant, snapshot de elegíveis, voto único e transações foram preservados. Nenhuma migration é necessária.
- O script da página usa `?v=08-17` para invalidar o cache do `application.js` após `collectstatic` da release.

## Evidência local e limites

O teste de fluxo integrado executa endpoints Django de criação de apresentação, três perguntas, salvamento, marcação como pronta, criação e configuração da sessão. Três clientes HTTP independentes entram antes do início, aparecem como conectados e elegíveis, recebem cada pergunta, votam uma vez e levam o SmartFlow até a finalização com nove respostas. Outro teste prova que presença, ingresso e voto manual não mudam a revisão estrutural.

`node tests/live_client_stability.mjs` executa o JavaScript real em um ambiente de navegador simulado: 61 segundos com socket aberto sem reload, eventos transitórios sem reload, fallback HTTP após queda e reconexão. É teste de lógica do cliente, **não um navegador real nem um teste de rede WSS**. Nesta sandbox, Chrome falhou ao iniciar com `setsockopt: Operation not permitted` e Firefox falhou ao criar o diretório Snap em `/run/user`; não se desabilitou a sandbox. O harness Channels com SQLite também não concluiu o handshake, inclusive antes da autorização do consumer, e não foi usado como prova de WSS externo.

Critérios ainda **não validados efetivamente**: 60 segundos em navegador real com WSS pelo proxy/Cloudflare, estabilidade de três dispositivos reais, fallback e reconexão no iPhone 11, e ausência de rolagem/defeitos visuais no viewport 414 × 896. O ciclo completo foi validado por clientes HTTP de teste, não por três celulares simultâneos. Não declarar a implantação corrigida antes de repetir o roteiro abaixo.

## Atualização consolidada da demonstração, somente pelo proprietário

1. Revisar este diff e executar a suíte no checkout DEV. Criar um checkpoint aprovado por procedimento separado; esta missão não faz commit, push nem deploy.
2. Em janela de manutenção, preservar backup verificável do banco demo, release anterior, arquivos estáticos e configuração da unidade; registrar o rollback. Não copiar banco/segredos do DEV e não alterar Tunnel, Access, Nginx ou Redis para esta correção.
3. Atualizar **somente** o checkout independente `/var/www/mivote_demo` para o checkpoint aprovado, com a configuração demo já existente. Executar `bash scripts/demo-preflight.sh` e `.venv/bin/python manage.py check --deploy --settings=config.settings.demo` com o arquivo de ambiente demo carregado pelo operador. `migrate --plan` deve indicar nenhuma mudança de esquema.
4. Executar `.venv/bin/python manage.py collectstatic --noinput --settings=config.settings.demo`. Reiniciar apenas a unidade Daphne da demonstração em janela autorizada. Conferir que CSS e o `application.js?v=08-17` são servidos; não reutilizar cache antigo no iPhone.
5. Abrir sessão nova com três perguntas e SmartFlow. Em três navegadores/celulares independentes, entrar antes do início e aguardar **conectados = 3**. Confirmar WSS `/ws/participant/<UUID>/` com resposta 101 e estabilidade por 60 segundos sem sequência repetida de connect/disconnect; conferir presença e elegíveis = 3. Votar nas três perguntas; verificar nove respostas, avanço único e finalização. Em uma quarta aba, testar ingresso tardio e ausência de elegibilidade na pergunta atual. Interromper WSS em um cliente e verificar voto por HTTP; restaurar WSS e conferir recuperação do estado sem voto duplicado.
6. Se o gate falhar, restaurar o release anterior e os estáticos correspondentes, reiniciar apenas Daphne demo, confirmar estado do banco e repetir preflight. Não desfazer votos nem restaurar banco por cima de dados novos sem decisão explícita sobre perda de dados.

**Gate externo:** manter Cloudflare Access e o bloqueio direto da origem. A demonstração atual continua restrita ao proprietário; a integridade conhecida do Ubuntu impede uso por clientes reais.
