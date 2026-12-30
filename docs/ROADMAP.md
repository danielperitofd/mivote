# Roadmap incremental — MiVote 3.0

## Missão 17 — Assinaturas e pagamentos (checkout DEV)

Modelos financeiros, referência versionada a preços Stripe, reserva idempotente de Checkout, Portal restrito, webhook assinado, conciliação recuperável e métricas financeiras separadas por moeda e ambiente foram preparados com integração desligada por padrão. Migration aditiva `billing.0006`. Testes SQLite usam mocks; teste concorrente PostgreSQL foi preparado e não executado. O SDK `stripe==17.1.0` não pôde ser obtido pela sandbox e não foi testado contra a API real. Estornos/contestações permanecem em revisão humana, sem cálculo líquido. A ativação depende de instalação do SDK em ambiente candidato, sandbox Stripe, PostgreSQL isolado, agendamento de conciliação, política fiscal/estornos, backup/restauração e infraestrutura íntegra. Ver `PAYMENT_ENGINE.md` e `STRIPE_SETUP.md`. Nenhuma cobrança real foi habilitada.

## Missão 16 — Landing comercial (checkout DEV)

Landing com hero definitivo, Try MiVote local, catálogo dinâmico, prova social condicionada a autorização e reprocessamento seguro de imagens, SEO e navegação responsiva implementada. Migration aditiva `billing.0005` mantém logos anteriores privadas. Testes SQLite e JavaScript locais não substituem homologação visual, instalação da nova dependência no release ou aprovação operacional da infraestrutura. Consulte `COMMERCIAL_LANDING.md`.

> Estado em 2026-12-12: Missões 12–12.2 prepararam saúde operacional e endureceram o pipeline DEMO. Manutenção HTTP, quiescência dos escritores e rollback condicionado foram simulados; alterações de requirements seguem bloqueadas. Aplicação da migration, instalação do auxiliar protegido, implantação, restauração real e homologação de infraestrutura permanecem pendentes. O servidor Ubuntu atual não está aprovado para produção comercial.

**Estado:** proposta. A Missão 02 autorizou apenas a fundação técnica da fase 1, sem implantação nem interfaces definitivas. Mockups e demais fases ainda exigem aceite do proprietário. Os testes da tabela são gates completos futuros; os testes efetivamente executados constam em `FOUNDATION.md`.

| Fase | Entrega e dependências | Critérios de aceite e testes |
| --- | --- | --- |
| 0. Diagnóstico e decisão | Confirmar branch, checkout, infraestrutura local, dados reais Supabase, capacidade, backups; validar arquitetura systemd/Docker e política de migração. Depende de acesso somente leitura. | Inventário verificável, riscos priorizados, fonte e volume de dados, plano de rollback e decisões registradas. Nenhum serviço alterado. |
| 1. Mockups e fundação | Mockups de alta fidelidade aprovados; projeto Django 5.2, configuração por ambiente, PostgreSQL isolado, CI e testes básicos. Depende da fase 0 e aprovação de interface. | Tela e fluxos aprovados em desktop/mobile; `check --deploy`, testes e migrações em ambiente isolado; sem segredo no Git; acessibilidade inicial. |
| 2. Identidade e tenants | Allauth, e-mail, Google, perfil, tenant Free idempotente, equipes e CEO global. Depende da fundação e credenciais OAuth protegidas. | Cadastro e callback repetidos criam um tenant; recuperação e confirmação funcionam; testes de sessão, papel, tenant cruzado e IDOR passam. |
| 3. Enquetes e participação básica | Biblioteca, editor de escolha única, sessão independente, PIN/QR, lobby, voto e histórico. Depende de identidade e modelo de dados. | Fluxo fim a fim em desktop/mobile; PIN inválido/expirado tratado; voto duplicado impedido por restrição transacional; acesso cruzado negado. |
| 4. Tempo real e SmartFlow | ASGI, Channels, Redis, reconexão, cronômetro, avanço manual/automático, encerramento. Depende de sessões persistidas. | Estado do PostgreSQL prevalece após queda do Redis; concorrência e eventos repetidos não duplicam votos/avanços; testes de desconexão, atraso e carga definida. |
| 5. Tipos e relatórios | Múltipla, sim/não, escala, aberta, nuvem, quiz/ranking; CSV/PDF, analytics. Depende de modelo versionado e regras de privacidade. | Cada tipo tem validação, contagem e exportação corretas; relatório reproduz histórico; gráficos têm alternativa textual e testes de permissão. |
| 6. Comercial e CEO | Catálogo configurável, matriz de recursos, limites, assinaturas, cupons, Event Pass, gateway escolhido, dashboard CEO e auditoria. Depende de decisão comercial/jurídica e gateway. | Preço do frontend reflete backend; bloqueios são no servidor; webhooks verificados, repetidos e fora de ordem reconciliados; testes de cálculo MRR/ARR e acesso CEO. |
| 7. Recursos avançados | Importação, modelos, IA e cotas, personalização de marca, prova social autorizada. Depende de billing e consentimentos. | Cotas concorrentes corretas; importação valida formato; publicação de marca exige autorização vigente e é removida na revogação. |
| 8. Migração e homologação | Exportação, transformação, importação ensaiada, backup externo, restauração, execução paralela e corte planejado. Depende de todas as fases necessárias ao legado e aprovação. | Reconciliação de identidades, salas, perguntas e votos; restauração testada; UAT aprovado; plano de rollback exercitado; versão antiga permanece até aprovação expressa do corte. |

## Sequência de decisões

1. Confirmar estado local e inventário de infraestrutura, sem alterar serviços.
2. Aprovar escopo do primeiro lançamento, política de contas/participantes e dados legados a migrar.
3. Validar mockups de alta fidelidade e design system antes de interfaces definitivas.
4. Aprovar limites e preços finais, moeda, gateway, impostos, reembolso e política de retenção antes do módulo comercial.
5. Aprovar janela de migração e publicação somente após homologação e restauração testada.

## Gates transversais

Em cada fase: revisão de permissões e isolamento, migrações reversíveis, teste automatizado relevante, acessibilidade das telas alteradas, inventário de segredos, observabilidade sem dados sensíveis e registro de riscos. Não usar dados reais em testes sem base e proteção adequadas.

## Progresso da fase 2

A Missão 03 implementou a base de identidade, provisionamento e página provisória no checkout; consulte `IDENTITY.md`. A fase 2 permanece aberta até callback Google real, SMTP, controle CEO formal, separação operacional dos ambientes e aprovação dos mockups das interfaces definitivas.

A auditoria 03.2 bloqueou o segundo checkpoint por recriação de associação de proprietário excluída e por proteção insuficiente do executor PostgreSQL. A Missão 03.3 corrigiu esses caminhos no checkout. O proprietário informou nova homologação automatizada em PostgreSQL isolado: **40/40 testes aprovados em 3,212 s**, sem ignorados. O Codex não executou essa suíte PostgreSQL na auditoria 03.4. Versionamento e implantação são decisões distintas; a implantação permanece pendente.

## Progresso visual — Missões 04.1 a 04.3

- 04.1 registrou mapa de telas, fluxos, arquitetura de templates e wireframes em `VISUAL_ARCHITECTURE_04_1.md`.
- 04.2 produziu protótipo HTML/CSS/JS local e navegável em `prototype/`. O proprietário validou a primeira dobra da landing e aprovou explicitamente o padrão visual do editor; dashboard e editor servem como referência visual do shell autenticado.
- 04.3 consolida o padrão no protótipo e refina apresentação ao vivo, participante, resultados, planos e CEO, com telão dedicado. Dados, gráficos, PIN, SmartFlow e CSV são simulações locais; nenhum módulo funcional Django de enquetes, sessão, voto, cobrança ou painel CEO decorre desta etapa.
- Antes da integração definitiva: revisão visual em navegador, contraste e teclado, definição de conteúdo jurídico/comercial, componentes Django e testes de autorização, isolamento, concorrência e acessibilidade. A implantação da Missão 03 continua pendente.

## Checkpoint 04.4 e próxima missão

O proprietário encerrou a fase de refinamento visual do protótipo. As nove interfaces locais, incluindo telão dedicado, ficam preservadas como referência para a **próxima missão: integração definitiva do Design System e das interfaces com Django**, sujeita a escopo e autorização próprios. A auditoria 04.4 confirmou branch `mivote-3.0-django`, base `642976c`, links e assets locais, sintaxe JavaScript, ausência de arquivos sensíveis no conjunto proposto e nenhuma alteração na aplicação Django ou no legado. A suíte `config.settings.test` em SQLite de teste em memória executou 40 testes: 38 aprovados e 2 ignorados; nenhum PostgreSQL foi usado.

As demonstrações de voto, PIN, QR, participantes, resultados, planos e CEO não representam dados ou serviços reais. O SmartFlow real deverá avançar segundo regras persistidas e respostas dos participantes elegíveis, com política explícita para desconexão, atraso e concorrência; um temporizador isolado não atende ao requisito. Antes de integrar, validar responsividade nas larguras de referência, navegação interativa, foco, teclado, contraste, reflow e ausência de rolagem horizontal em navegador local. Permanecem pendentes duplicação e reordenação de perguntas, configuração de sessão e os demais itens listados em `prototype/README.md`.

## Missão 05 — implementação funcional no DEV

O checkout recebeu o app `presentations` com apresentação, pergunta de escolha única e alternativa persistidas; CRUD, duplicação, reordenação e autorização por tenant no backend. O workspace passa a mostrar indicadores reais e apresentações recentes. Landing, conta, lista e editor usam o Design System aprovado, com layouts reutilizáveis; as telas de sessão, participação, telão, resultados e CEO são estruturas sem dados fictícios e sem função de voto. O protótipo permanece como referência versionada.

Esta entrega **não** ativa sessões, PIN/QR reais, WebSockets, voto, SmartFlow, relatórios, checkout ou permissões CEO específicas além da proteção do placeholder. A migração nova `presentations.0001_initial` não foi aplicada a PostgreSQL nesta missão. A suíte SQLite de teste em memória verifica o domínio e preserva os testes anteriores; os testes de concorrência PostgreSQL ficam preparados e ignorados até autorização expressa e banco isolado. Consulte `PRESENTATIONS.md` para decisões, riscos, critérios e comandos de homologação.

## Missão 05.1 — preparação do DEV persistente

O módulo `config.settings.development` passou a exigir segredo e senha exclusivos do DEV e fixa a identidade do banco PostgreSQL local. O comando idempotente `create_demo_user` prepara somente conta comum, e-mail demonstrativo verificado, workspace pessoal e plano Free, reutilizando o serviço multi-tenant. A execução no PostgreSQL, as migrações e a abertura do servidor ficam a cargo do proprietário, após a verificação explícita da conexão descrita em `DEVELOPMENT_05_1.md`. A suíte SQLite em memória executou 64 testes, com 60 aprovados e quatro ignorados; nenhuma operação PostgreSQL foi feita nesta etapa.

## Missão 05.2 — auditoria e homologação funcional

O proprietário informou homologação manual no DEV local em `http://127.0.0.1:8095/`: landing Django, login demonstrativo, dashboard, workspace pessoal, criação da apresentação “Hábitos Transformadores”, três perguntas com alternativas e persistência após logout e novo login. Trata-se de evidência reportada pelo proprietário; esta auditoria não acessa o banco DEV nem o servidor. O procedimento local foi corrigido para usar `host(inet_server_addr())` e a porta 8095.

Backlog registrado para etapa posterior, sem implementação nesta auditoria: saudação pelo primeiro nome; breadcrumb contextual; compactação dos títulos na lista de perguntas; título e descrição em configurações da apresentação; salvamento conjunto das alternativas; cadastro de perguntas e alternativas em lote.

**Próxima missão proposta — 06:** sessões interativas reais com PIN exclusivo por sessão, QR funcional, lobby, identificação opcional de participantes, controle do ciclo de vida, respostas persistidas e preparação para WebSockets e SmartFlow. Antes de implementá-la, definir identidade de participante e política de voto único, expiração e aleatoriedade do PIN, estados e transições concorrentes da sessão, isolamento multi-tenant, privacidade e testes de repetição/concorrência. Nenhum desses módulos foi implementado na Missão 05.2.

## Missão 06 — motor de sessões no checkout DEV

O app `live_sessions` implementa snapshots de perguntas e alternativas, PIN ativo exclusivo, lobby, ingresso anônimo com token em sessão HTTP, voto único persistido, controle manual do ciclo de vida, resultados autorizados, central do apresentador, telão independente e participante mobile. O dashboard mostra sessões abertas, inscritos e respostas reais; editor e sidebar abrem os fluxos funcionais. A atualização inicial consulta revisões por HTTP a cada cinco segundos. `qrcode==8.2` foi registrado para gerar SVG local após instalação no venv. Nenhum WebSocket ou SmartFlow automático foi ativado. Consulte `LIVE_SESSIONS.md` para regras, limites, riscos e roteiro de homologação. Migração PostgreSQL e testes concorrentes PostgreSQL permanecem pendentes de autorização específica.

## Missão 06.1 — consolidação para o quinto checkpoint

O proprietário informou homologação da Missão 06 no DEV persistente: 76/76 testes PostgreSQL aprovados, biblioteca QR instalada, migração aplicada e primeira sessão real finalizada com três perguntas e participação de 100% na última. Esta consolidação atualizou a comunicação da landing, a navegação contextual, a prévia 16:9 e o estado visual de encerramento; separou respostas da pergunta atual, respostas acumuladas e inscritos. A consulta pública de PIN por GET recebeu o mesmo limite de tentativas do POST. A auditoria local usa somente `config.settings.test` e SQLite em memória. A Missão 07 fica documentada, sem implementação nesta etapa.

## Missão 07 — tempo real e SmartFlow no checkout DEV

Foram adicionados roteamento ASGI/Channels, consumers autorizados por papel, grupos separados por audiência, notificações pós-commit, presença temporária com TTL, reconexão e fallback HTTP. O banco persiste o conjunto elegível ao abrir cada pergunta e decide o avanço por participação sob lock da sessão. O modo com prazo guarda deadline no banco e requer execução externa periódica do comando `process_live_deadlines`; nenhum agendador foi instalado. A migração `live_sessions.0002` altera os modos de avanço e cria o snapshot de elegibilidade. A integração com Redis e os testes de concorrência PostgreSQL continuam pendentes de homologação autorizada. Consulte `SMARTFLOW.md` para regras e procedimento.

## Missões 07.1 e 07.2 — descoberta e estabilidade DEV

07.1 levou a configuração SmartFlow ao topo do lobby e separou modo, prazo, resultados e encerramento. 07.2 corrige o acesso direto à sessão após novo login, validando membership antes de recuperar o tenant ativo; o polling deixa de consultar quando a autorização expira. Scripts locais preservam a chave DEV e gerenciam apenas processos comprovados do checkout, com porta fixa e verificação do banco. A sessão específica relatada pelo proprietário ainda precisa de diagnóstico somente leitura no banco DEV pelo proprietário; nenhum banco persistente ou processo atual foi acessado nesta implementação.

## Missão 07.3 — presença, elegibilidade e gate de Beta privada

O fallback HTTP renova presença autenticada do participante, inclusive com a aba oculta, e a UI distingue HTTP funcional de reconexão e ausência de servidor. A pergunta sem elegíveis oferece recuperação explícita sob lock, somente antes de qualquer elegibilidade ou voto. Testes SQLite automatizam três participantes independentes, voto único e avanço SmartFlow. Handshake real de navegador, Redis compartilhado isolado, concorrência PostgreSQL, HTTPS/WSS, QR externo e executor de prazos permanecem gates antes de Beta privada; consulte `SMARTFLOW.md`.

## Missão Beta 01 — pacote de publicação preparado

A prioridade passa a Beta privada em VPS independente; novos módulos comerciais, relatórios avançados e CEO completo ficam suspensos. O checkout recebeu settings Beta isoladas, cadastro público fechado, cache/Channels Redis dedicados, comando de convite, modelos Nginx/Systemd/Redis, scripts de pré-verificação e testes isolados de Redis/WSS, além de roteiro funcional SQLite. Nenhum serviço, DNS, banco persistente ou ambiente externo foi alterado. A publicação permanece condicionada aos gates de handshake real, Redis entre processos, PostgreSQL concorrente, SMTP, HTTPS/WSS, QR externo, executor de prazos, backup/restauração e integridade do novo sistema operacional. Consulte `BETA_DEPLOYMENT.md`.

## Beta 02 — demonstração temporária preparada

O pacote `config.settings.demo`, o comando `create_demo_presenter`, modelos em `deploy/demo/`, o preflight e os testes foram preparados no checkout DEV para uma instalação futura independente em `/var/www/mivote_demo`. Não houve implantação nem mudança de banco, Redis, Nginx, Cloudflare ou serviços. A demonstração no servidor atual é restrita ao proprietário, pois a integridade das permissões do Ubuntu é insuficiente para clientes reais. Consulte `DEMO_DEPLOYMENT.md` para a sequência operacional, gates e rollback.

## Missão 08 — acesso de participantes preparado

O fluxo anônimo por PIN/QR permanece no backend; sala, status, voto e WebSocket exigem identidade vinculada à sessão Django. O WebSocket do participante ganhou caminho próprio `/ws/participant/<uuid>/`, separado dos caminhos privados do apresentador e telão. `PARTICIPANT_ACCESS.md` inventaria rotas, arquivos estáticos, política Access futura e gates de rate limiting, WSS e infraestrutura. Nenhuma proteção Cloudflare ativa foi alterada; a liberação externa continua bloqueada.

## Missão 08.17 — núcleo funcional estabilizado no checkout

Presença, ingresso e respostas sem transição de pergunta deixaram de incrementar a revisão estrutural; o cliente atualiza indicadores por status HTTP sem fechar o WebSocket. Limites de handshake por identidade complementam o limite amplo por peer, sem confiar em cabeçalhos de proxy. Testes locais cobrem criação e configuração pelo Django, três participantes independentes, três perguntas, nove votos e finalização SmartFlow. Simulador do JavaScript verificou 61 segundos sem reload e reconexão; navegador real, WSS via Cloudflare e iPhone permanecem gates de homologação. Consulte `MISSION_08_17.md`.

## Missão 09 — Quiz e automação no checkout DEV

O Quiz adiciona modalidade persistida, alternativa correta por pergunta, snapshot da modalidade e da correção, pontuação e tempo de resposta no servidor, ranking e pódio. O lobby, a pergunta, a correção e o pódio usam prazos persistidos e o executor idempotente existente; controles manuais e enquetes anteriores permanecem. A central distingue votos da pergunta atual, anterior e acumulados. Testes SQLite percorrem dez perguntas com três clientes HTTP, mas WSS, navegador mobile, Redis e PostgreSQL persistente/concorrente continuam gates de homologação. Consulte `QUIZ.md` para migrações, precisão operacional e atualização segura.

**Ajuste de temporizadores da Missão 09:** o Quiz espera o prazo integral da pergunta mesmo após todos votarem; enquetes mantêm a regra anterior. O cronômetro usa deadline e horário do servidor nos status HTTP e indica processamento ao chegar a zero. O modelo de timer DEMO no repositório passa a iniciar uma execução após 1 s de inatividade, com precisão de agendamento de 100 ms; a latência real inclui inicialização e carga. Nenhum serviço ativo foi alterado.

## Missão 10.5 — MiVote Express no checkout DEV

A importação `MIVOTE-IMPORT-V1` ganhou identidade MiVote Express, revisão em lote, Prompt Studio local, modelos TXT, autorização de backend por feature Premium e concessão explícita por tenant. O plano Free permanece sem acesso global. As migrations aditivas `billing.0002` e `presentations.0003` guardam concessões e recibos de confirmação idempotente. O fluxo salva rascunhos em transação; o Quiz mantém pendências de correção antes de ficar pronto. Testes locais SQLite cobrem limites, isolamento, reenvio, rollback e entrada malformada. Aplicação das migrations, concessão no DEMO e validação visual em navegador real permanecem pendentes de homologação autorizada; não houve implantação.

## Missão 11 — identidade oficial e Production Readiness

O slogan institucional passa a ser **MiVote · Meu Voto Inteligente** nos templates Django públicos, metadados e documentação institucional. O slogan próprio do MiVote Express permanece. A auditoria de `PRODUCTION_READINESS.md` distingue implementação local, testes e homologação operacional; o relato do proprietário sobre quatro participantes simultâneos foi registrado sem tratá-lo como teste repetido nesta missão. A publicação comercial está bloqueada por infraestrutura confiável, validação WSS/Redis/deadlines em ambiente final, SMTP e recuperação, backup/restauração, privacidade, testes de carga e definição de planos/cobrança. Próxima prioridade: infraestrutura segura e observabilidade, seguida de homologação ponta a ponta em celulares reais. Nenhuma funcionalidade comercial nova foi implementada nesta missão.
# Missão 13 — Customer Journey & Identity (checkout DEV)

Cadastro Allauth com nome e confirmação obrigatória foi integrado a onboarding persistente de até três etapas, perfil pessoal e dashboard inicial contextualizado. O provisionamento multi-tenant existente continua idempotente e condicionado ao e-mail verificado; clientes antigos não são forçados ao fluxo novo. Cadastro público e Google permanecem fechados por padrão. A migration aditiva `accounts.0002_customerprofile` aguarda aplicação autorizada. SMTP, OAuth, responsividade visual real e concorrência PostgreSQL exigem homologação externa; ver `CUSTOMER_JOURNEY.md`.
# Missão 14 — Business Model, Subscription Plans & Entitlements

## Missão 15 — MiVote CEO Command Center (checkout DEV)

Painel CEO restrito a superusuário staff ativo, com indicadores reais, clientes, usuários, catálogo, concessões individuais, prova social sob aprovação, observabilidade e auditoria administrativa. Migration aditiva `billing.0004`; nenhuma cobrança ou receita fictícia. A composição pública da prova social permanece para a Missão 16; assinaturas e pagamentos, para a Missão 17. Homologação PostgreSQL, visual e operacional continua pendente.

O catálogo aprovado foi modelado em `PlanPrice` decimal e features com disponibilidade técnica. `init_plans` passou a inserir apenas itens ausentes, preservando preços e concessões administrados. Cotas de apresentações, perguntas e participantes foram conectadas aos serviços backend; sessões novas congelam a capacidade de inscrição. A página de planos e Meu Plano leem dados do banco. Pro/Premium mantêm contratação indisponível, e recursos planejados são identificados. Migrations `billing.0003` e `live_sessions.0006` aguardam aplicação autorizada. Cobrança, acesso histórico por janela, carga real e painel CEO completo permanecem pendentes; ver `BUSINESS_MODEL.md`.

## Missão 19.1 — Stripe Sandbox em VM independente

Preparar settings exclusivas, bloqueio de Stripe Live/PIX, verificação de identidade PostgreSQL, catálogo aprovado e roteiro de vinculação/validação com Stripe CLI. O motor financeiro da Missão 17 permanece intacto. Testes locais usam mocks e banco SQLite em memória; nenhum ambiente publicado ou conta Stripe é acessado. Próximo gate: homologação operacional em VM confiável, com PostgreSQL/Redis próprios, TLS válido, webhooks de teste, conciliação e revisão financeira do CEO. Ver `STRIPE_SANDBOX.md`.

## Missão 19.2 — experiência financeira e comercial no checkout WORK

Minha Assinatura passa a apresentar cotas, recursos, comparação do catálogo, estados de assinatura e histórico financeiro autorizado mesmo com cobrança desligada. O CEO apresenta os indicadores já conciliados por BRL/USD e Sandbox/Live, estados vazios e filtro temporal de faturas pagas; indicadores de contratos permanecem em tempo presente. O motor de conciliação e os preços aprovados não foram alterados. Integração externa Stripe, PIX e homologação operacional em VM confiável continuam pendentes; não há publicação nesta etapa. Ver `PAYMENT_ENGINE.md`.

## Missão 19.3 — MiVote Analytics no checkout WORK

Relatórios avançados usam snapshots e votos de sessões finalizadas: inscrições, elegibilidade, participação, distribuição, acertos e dificuldade; o Quiz reutiliza o ranking existente. PDF e XLSX locais foram integrados aos direitos técnicos e comerciais de Pro/Premium, concessões individuais e janela de histórico; Free mantém resultados básicos. Exportações individuais exigem apelido informado para todos os inscritos e são limitadas por volume. A migration aditiva `billing.0007` marca os dois recursos como implementados. Homologação visual, acessibilidade, desempenho em carga e PostgreSQL isolado permanecem pendentes. Não houve deploy. Ver `ANALYTICS.md`.
