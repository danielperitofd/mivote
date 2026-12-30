# Missão 17 — Motor de assinaturas e pagamentos

**Missão 19.1:** a preparação de uma VM Stripe Sandbox independente está em [STRIPE_SANDBOX.md](STRIPE_SANDBOX.md). O motor desta missão, o SDK e a versão de API permanecem inalterados; a homologação externa ainda está pendente.

Identidade: **MiVote · Meu Voto Inteligente**. Estado: implementação no checkout DEV, **desabilitada por padrão e não homologada com a Stripe real**. Nenhuma cobrança, conta Stripe ou banco persistente foi acessado nesta missão.

## Arquitetura

O catálogo permanece em `Plan`/`PlanPrice`; direitos efetivos continuam em `PlanFeature`, `TenantFeatureGrant` e `entitlements`. `StripePriceReference` vincula uma versão imutável de valor, moeda e período ao Product/Price de um ambiente Stripe. A referência antiga é preservada para assinaturas contratadas antes de reajustes. A administração Django permite criar uma referência e retirar `is_current`, com justificativa e auditoria. O checkout relê o preço local e consulta o preço externo para comparar produto, moeda, centavos e intervalo. Free e Enterprise não são contratáveis por este fluxo; nenhuma anuidade USD foi criada.

`BillingCustomer`, `CheckoutAttempt`, `BillingSubscription`, `BillingInvoice`, `BillingPayment` e `BillingEvent` registram identificadores externos, vigência, estado, tentativas e eventos. Valores de dinheiro usam `Decimal` no catálogo e inteiros na menor unidade monetária para faturas. IDs e constraints impedem duplicação; o bloqueio do `Tenant` serializa reservas de checkout e aplicação de plano sem `FOR UPDATE` sobre joins anuláveis. Uma tentativa cujo resultado de rede é incerto fica bloqueada para revisão, evitando segunda cobrança. Não há chamadas Stripe dentro das transações que bloqueiam o tenant.

O único benefício automático vem de fatura Stripe conciliada como paga, de cobrança automática, com um item da assinatura e preço vinculados ao checkout concluído. O retorno do Checkout não concede plano. O `paid_through` persiste a vigência financeira; a consulta da assinatura não a estende por si. A expiração local idempotente retoma o Free após o fim da vigência paga, mesmo se a API Stripe estiver indisponível, preservando apresentações, votos, resultados e concessões individuais. Mudanças manuais do plano pelo CEO não são sobrescritas. Tenant com plano administrado fora do Free não inicia checkout automático; conflitos de pagamento exigem revisão humana.

## Eventos e recuperação

`POST /integrations/stripe/webhook/` é a única exceção CSRF e valida assinatura sobre o corpo bruto. Rejeita eventos de ambiente incompatível. Eventos são deduplicados pelo ID; faturas, assinaturas e checkouts são recuperados do fornecedor antes da conciliação, para não aplicar snapshots antigos. `checkout.session.completed` e `.expired` atualizam apenas tentativas vinculadas ao tenant e cliente; `invoice.paid`/`.payment_failed` atualizam fatura e vigência; `customer.subscription.created`/`.updated`/`.deleted` reconsultam o estado atual. Estornos e contestações ficam registrados para revisão, sem alterar benefícios automaticamente. Eventos falhos são preservados com código sanitizado; `reconcile_billing --limit 100` expira vigências locais mesmo com integração desabilitada e, quando habilitada, tenta novamente eventos e atualiza assinaturas e checkouts abertos. A Stripe só permite recuperar eventos por tempo limitado, portanto o executor deve ser agendado e monitorado em infraestrutura confiável.

O Portal é liberado somente com uma configuração Stripe cuja alteração de plano esteja desabilitada, atualização de meio de pagamento habilitada e cancelamento ao fim do período. A aplicação não ativa PIX nem prorata mudanças de plano. O uso de cartão é realizado no Checkout hospedado; o MiVote não recebe números de cartão ou CVV.

## Métricas e privacidade

O CEO vê MRR/ARR contratados normalizados por periodicidade, receita bruta de faturas pagas, ticket médio por fatura paga e contagem de assinaturas com pagamento vencido, separados por BRL/USD e sandbox/live. Tenants com plano pago atribuído manualmente não entram como assinantes. Valores de sandbox não representam receita comercial. Taxas, valores líquidos, estornos reconciliados e inadimplência contábil permanecem indisponíveis. Logs não incluem payload do webhook, dados de cartão, segredos, cookies ou URLs privadas.

**Missão 19.2 — experiência financeira local:** Minha Assinatura apresenta plano e cotas efetivos, catálogo de preços e recursos do banco, estado e vigência das assinaturas e últimas dez faturas com pagamentos. O histórico financeiro permanece restrito ao proprietário ou administrador do workspace e visível para consulta mesmo quando a integração estiver desabilitada. Atribuição manual de plano não comprova pagamento; recurso planejado não equivale a acesso implementado. O painel CEO oferece filtro de 7, 30, 90 dias ou intervalo personalizado de até 366 dias: somente receita bruta e ticket médio de faturas pagas com `paid_at` no intervalo são filtrados. MRR, ARR, assinaturas ativas, pendências e distribuição por plano representam o estado atual. Faturas pagas sem `paid_at` permanecem fora do recorte temporal e exigem investigação de conciliação. O painel identifica explicitamente BRL/USD e Sandbox/Live e mostra estados vazios. Nenhuma integração externa foi habilitada nesta missão; a homologação Stripe Sandbox em VM independente continua pendente.

**Validação isolada da Missão 19.2:** `.venv-work`, `config.settings.test` e SQLite em memória: 274 testes Django executados, 262 aprovados, 12 ignorados e nenhuma falha. O teste JavaScript existente, `makemigrations --check --dry-run`, `pip check` e `git diff --check` passaram. As verificações ignoradas dependem de PostgreSQL ou Redis isolados; telas em navegador real e integração Stripe externa continuam sem homologação.

## Migrations e testes

Migration aditiva `billing.0006` cria os registros financeiros sem alterar migrations anteriores ou dados de sessões. Tests SQLite com mocks cobrem autorização, preço divergente, CSRF, assinatura, duplicidade, ordem de eventos, fatura paga, expiração, override manual e separação de ambientes. `tests/test_postgresql_payments.py` prepara concorrência de reservas com conexões independentes; sua execução requer homologação PostgreSQL isolada autorizada. SDK `stripe==17.1.0` e API `2025-08-27.basil` são as versões fixadas. A instalação do SDK oficial em ambiente descartável falhou por DNS na sandbox; os métodos reais, webhooks sandbox, Portal, concorrência PostgreSQL, precisão de relatórios financeiros e recuperação operacional ainda não foram homologados.

## Limites antes de habilitar cobrança

Não habilitar a integração sem: instalação e smoke test do SDK oficial em ambiente candidato isolado; testes ponta a ponta com conta Stripe **de teste** e webhook versionado; ensaio de migrations, backup/restauração, concorrência PostgreSQL e falhas de rede; agendamento confiável da conciliação; revisão de cancelamento, estornos, contestações, tributação e notas fiscais; testes de arredondamento e auditoria CEO. O pipeline de implantação atual bloqueia mudanças em `requirements.txt`; não contorná-lo. Pagamentos reais e produção comercial permanecem bloqueados.

Fontes oficiais: [Stripe Checkout](https://docs.stripe.com/payments/checkout), [webhooks de assinaturas](https://docs.stripe.com/billing/subscriptions/webhooks), [objeto Invoice da API fixada](https://docs.stripe.com/api/invoices/object?api-version=2025-08-27.basil), [versão e opções do SDK Python](https://github.com/stripe/stripe-python).

## Homologação complementar — 14/12/2026

SDK Stripe 17.1.0 instalado no ambiente virtual DEV. Suíte PostgreSQL com 235 testes, 233 aprovados e 2 ignorados. Redis isolado: 2 testes aprovados. Nenhuma falha ou erro. A integração externa com Stripe Sandbox permanece pendente. Nenhuma cobrança real foi realizada.
