# MiVote CEO Command Center — Missão 15

## Atualização financeira da Missão 17

A área Financeiro consulta assinaturas e faturas conciliadas: MRR/ARR contratados, receita bruta recebida, faturas pendentes, assinaturas com pagamento vencido, cancelamentos, distribuição por plano e ticket médio de faturas pagas. Moedas BRL/USD e ambientes sandbox/live são separados. Tenants com plano pago atribuído manualmente não contam como assinantes. Estornos e contestações ficam em revisão humana e aparecem como contagem de eventos; taxas, líquido e inadimplência contábil ainda não são divulgados. Com a integração desabilitada, os indicadores de receita seguem identificados como indisponíveis. Nenhum pagamento real foi criado nesta missão. Ver `PAYMENT_ENGINE.md`.

Identidade: **MiVote · Meu Voto Inteligente**. Implementação no checkout DEV; sem implantação, homologação PostgreSQL ou validação visual em navegador real.

## Arquitetura e autorização

`apps.billing.ceo` concentra views administrativas; `ceo_required` exige usuário autenticado, ativo, `is_staff` e `is_superuser` em cada rota privada. Plano Premium ou Enterprise e membership de tenant nunca concedem acesso. `apps.billing.ceo_services` executa alterações sob `transaction.atomic()` e grava `CommercialAudit` na mesma transação. `Tenant.plan` é opcional; as consultas de bloqueio usam `select_for_update()` na linha principal, sem junção anulável. Alterações de cota de plano bloqueiam os tenants associados em ordem de PK antes de bloquear `PlanFeature`; alterações individuais bloqueiam o tenant antes do grant. Exige-se POST, CSRF, confirmação e justificativa para alterações. Não há impersonação, edição de superusuário, exclusão de cliente nem comando de infraestrutura.

O Django Admin comercial existente também exige justificativa para salvar alterações, usa os mesmos serviços transacionais de preço, plano, feature e concessão, e impede exclusões pelo painel. Códigos estáveis de planos e features e a disponibilidade técnica das features ficam somente leitura; novos planos/preços não são criados por esse caminho. O plano Free não pode ser desativado. Concessões pelo Admin rejeitam features não implementadas. `TenantAdmin` mantém plano e estado em somente leitura nas alterações; essas operações passam pelo CEO e pela auditoria.

## Módulos e rotas

| Módulo | Rota | Origem |
| --- | --- | --- |
| Visão executiva | `/ceo/` | User, EmailAddress, CustomerProfile, Tenant, Presentation, LiveSession, Participant, Response, ImportReceipt e TenantFeatureGrant |
| Usuários | `/ceo/users/` | User, EmailAddress e memberships |
| Clientes/workspaces | `/ceo/clients/` e `/ceo/clients/<uuid>/` | Tenant, Membership, entitlements e agregados por tenant |
| Plano e suspensão | `/ceo/clients/<uuid>/change/` | Tenant; conteúdo e histórico preservados |
| Concessão individual | `/ceo/clients/<uuid>/grants/<id>/` | Feature e TenantFeatureGrant |
| Catálogo | `/ceo/catalog/` e `/ceo/catalog/<id>/` | Plan, PlanPrice, PlanFeature |
| Edição comercial | `/ceo/catalog/<kind>/<id>/change/` | Serviços transacionais auditados |
| Financeiro | `/ceo/finance/` | Preços vigentes e tenants por plano; receita indisponível |
| Operação | `/ceo/operations/` | `operational_snapshot()` e contadores agregados da hora |
| Auditoria | `/ceo/audit/` | CommercialAudit, somente leitura |
| Prova social | `/ceo/social/` | SocialProof e fluxo de autorização |
| Logomarca pública | `/social/logo/<id>/` | Apenas SocialProof aprovada, autorizada e visível |

Listas de usuários, workspaces, candidaturas e auditoria têm paginação; usuários e workspaces possuem busca, e workspaces também filtros de plano e estado. O dashboard aceita 7, 30 e 90 dias ou intervalo validado até 366 dias. Indicadores de estoque são totais históricos; séries temporais e novos cadastros respeitam o filtro. Inscrições em sessões não são pessoas únicas. Tenants em planos pagos não são assinantes pagantes. MRR, ARR, receita, inadimplência e assinaturas permanecem indisponíveis.

## Gestão comercial

O catálogo aprovado da Missão 14 não é regravado por esta migration. Preços mantêm `DecimalField`; códigos estáveis de Plan e Feature não são editados no CEO. A interface distingue recursos implementados de planejados. O CEO pode alterar nome, descrição, ordem, visibilidade, estado, preços existentes e `PlanFeature`, com registro de responsável, momento, operação, justificativa e valores antes/depois. Não cria preço anual USD, Enterprise ou assinatura. Concessões individuais prevalecem sobre o plano; recursos marcados não implementados não podem ser concedidos como disponíveis. O plano Free não pode ser desativado pelo CEO, preservando o provisionamento.

## MiVote Social Proof

`SocialProof` vincula instituição e tenant. O fluxo é candidatura → revisão → aprovação ou revogação. A candidatura não publica a logomarca. A aprovação exige referência de autorização e logomarca; registra horário e responsável. Revogação desativa imediatamente a consulta e a rota pública e zera a referência de autorização. A consulta pública filtra `approved`, `authorized`, `is_visible`, referência não vazia e logomarca existente. A logo é armazenada no banco, evitando exposição por uma pasta de mídia pública antes da aprovação. Aceita PNG e WebP com assinatura, dimensões e tamanho limitados; rejeita SVG. Uma etapa de decodificação e reprocessamento integral de imagens ainda é recomendada antes da publicação comercial. Nenhuma instituição foi cadastrada ficticiamente.

## Dados, migrations e testes

Migration aditiva `billing.0004`: `CommercialAudit.operation`, `CommercialAudit.justification` e `SocialProof`. Não altera migrations anteriores nem dados comerciais existentes. `tests/test_ceo.py` cobre autorização, POST/CSRF, alteração de plano com preservação de conteúdo, preço decimal, concessão/revogação, prova social e indicadores reais. A suíte PostgreSQL e a responsividade visual requerem homologação posterior em ambiente isolado.

## Pendências das Missões 16 e 17

Missão 16: composição pública de prova social com revisão jurídica e da mídia, sem publicação automática. Missão 17: assinaturas, pagamentos, transações e métricas financeiras reais. Antes de produção: verificar cadeia de autorização institucional, decodificação/reprocessamento de imagens, concorrência PostgreSQL, desempenho das agregações em volume, observabilidade histórica e restauração de backups em infraestrutura íntegra.
