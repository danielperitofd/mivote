# Missão 14 — catálogo comercial e autorização

## Atualização da Missão 17

O catálogo aprovado e o serviço de entitlements permanecem a fonte de autorização. A migration aditiva `billing.0006` introduz contratos e eventos financeiros separados do plano atual do tenant. `StripePriceReference` congela moeda, periodicidade e valor contratados; referências antigas permanecem vinculadas às assinaturas após reajuste. Checkout só aceita referências publicadas do catálogo e compara o preço remoto, sem aceitar valor enviado pelo navegador. A fatura paga e conciliada, com vigência válida, pode aplicar o plano; sucesso de Checkout sozinho não o faz. `paid_through` governa expiração. Concessões individuais e alteração administrativa posterior do plano são preservadas. `stripe==17.1.0` e API `2025-08-27.basil` estão fixados, mas a instalação do SDK foi bloqueada por DNS na sandbox; integração permanece desabilitada e sem homologação real. Ver `PAYMENT_ENGINE.md`.

Identidade: **MiVote · Meu Voto Inteligente**. Este documento registra o catálogo aprovado. A integração financeira da Missão 17 está desabilitada e sem homologação real; a capacidade de carga também não foi homologada.

| Plano | BRL mensal | BRL anual | USD mensal | Apresentações | Perguntas/apresentação | Participantes/sessão | Histórico |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Free | R$ 0 | — | — | 5 | 10 | 30 | 30 dias |
| Pro | R$ 29,90 | R$ 299,00 | US$ 5,99 | 50 | 50 | 100 | 180 dias |
| Premium | R$ 59,90 | R$ 599,00 | US$ 10,99 | ilimitadas comercialmente | 100 | 300 | 365 dias |
| Enterprise | sob consulta | — | — | negociado | negociado | negociado | negociado |

BRL e USD são preços independentes. Nenhuma anuidade USD foi definida. Free inclui Quiz, Enquete, SmartFlow, PIN/QR, pódio, ranking e resultados básicos. Pro acrescenta relatórios avançados e exportação PDF/Excel **planejados**. Premium acrescenta MiVote Express, Prompt Studio e importação em lote **implementados**, além de pesquisas avançadas, cores e logomarca **planejadas**. Enterprise exige negociação explícita; não recebe capacidade ilimitada implícita. A gestão institucional e o suporte prioritário permanecem planejados.

## Fonte de verdade e inicialização

`Plan`, `Feature`, `PlanFeature` e `TenantFeatureGrant` permanecem os modelos de autorização. `PlanPrice` guarda moeda, período e valor decimal; `Feature.is_implemented` distingue disponibilidade técnica. `CommercialAudit` registra alterações realizadas pelo Django Admin com autor, instante e valores antes/depois. Migrations novas: `billing.0003` e `live_sessions.0006`. A migration de billing marca somente o Express previamente existente como implementado. A migration de sessão adiciona `participant_limit_snapshot`; sessões históricas ficam com valor nulo e mantêm sua regra original.

`init_plans` insere **somente linhas ausentes**: é idempotente e não altera preço, publicação, limite ou concessão já administrados. No banco existente, Pro e Premium que já estavam não publicados continuam nesse estado até decisão administrativa explícita. A implantação deve executar o comando uma vez após migrations e verificar o catálogo; não há atualização automática em login. A página pública mostra o catálogo aprovado e informa que a contratação ainda não está disponível.

## Semântica das cotas

`entitlement()` retorna habilitação, limite, origem (`plan`, `grant` ou `unconfigured`) e disponibilidade técnica. `TenantFeatureGrant` tem precedência, inclusive quando desabilita. `quota_status()` calcula utilização, saldo e excesso. `enforce_quota()` é chamado sob transação e bloqueio do tenant para apresentações, da apresentação para perguntas e da sessão para participantes. Criação manual, duplicação e importação usam o mesmo serviço; importação é atômica. Inscrições contam identidades únicas `Participant`, independentemente do número de abas/WebSockets. Reconexão de identidade existente é resolvida antes do serviço de novo ingresso.

### Concorrência e compatibilidade PostgreSQL

Escritas sujeitas a cotas de apresentações e perguntas adquirem bloqueios na ordem **Tenant → Presentation**, dentro da mesma transação; a contagem e o entitlement são relidos após o bloqueio do tenant. A criação de sessão segue essa ordem e congela a capacidade então vigente. Inscrição de participante bloqueia a LiveSession e conta identidades persistidas após adquirir o bloqueio. Alterar `Tenant.plan` no PostgreSQL espera o bloqueio do tenant; a próxima operação lê o plano atualizado. `Tenant.plan` permanece opcional: consultas `FOR UPDATE` bloqueiam a linha principal sem `select_related("plan")`, que geraria `LEFT OUTER JOIN` incompatível com o bloqueio PostgreSQL. Nenhum tenant sem plano é excluído da consulta. Uma falha de cota ou importação reverte a transação inteira; nenhuma restauração automática apaga dados após downgrade. A execução SQLite não comprova a serialização no PostgreSQL; os testes concorrentes PostgreSQL devem ser homologados no banco isolado autorizado.

O limite de participantes é congelado em cada nova sessão. Um downgrade não encerra sessão iniciada nem altera votos. Sessões históricas anteriores à migration mantêm limite nulo. Limites operacionais de segurança são independentes das cotas comerciais; o teto padrão de novas inscrições por sessão é 500, configurável por `MIVOTE_OPERATIONAL_PARTICIPANT_CAP`. A janela comercial de histórico controla acesso futuro e **não apaga dados**; sua aplicação nas consultas históricas ainda está pendente, portanto não deve ser anunciada como restrição técnica ativa.

Após downgrade, conteúdo existente permanece consultável e editável. Novas operações que elevem utilização acima da cota são negadas, e reduções são permitidas. O catálogo incompleto falha fechado nos ambientes operacionais (`MIVOTE_REQUIRE_COMMERCIAL_CATALOG=True`); apenas fixtures legadas da suíte SQLite usam a exceção explícita de compatibilidade. **Inicializar e auditar o catálogo é gate obrigatório antes de uso comercial.** Enterprise sem cota explícita sempre falha fechado. Concessão individual do Express continua independente do plano Free.

## Limitações e próxima etapa

Não há pagamentos, assinatura, alteração automática de plano, retenção destrutiva ou painel CEO completo. Exportações PDF/Excel, pesquisas avançadas, identidade institucional e gestão centralizada estão planejadas. A administração Django existente permite ajustes autorizados e gera auditoria; a Missão 15 deverá oferecer painel CEO, aprovação de mudanças e governança comercial. Antes da produção: ensaiar migrations com backup e rollback, testar concorrência PostgreSQL no limite, validar load test das capacidades comerciais, revisar UI em navegadores reais e definir política de acesso ao histórico. Testes SQLite não homologam simultaneidade PostgreSQL nem cobrança.
