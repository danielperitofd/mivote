# Missão 19.1 — preparação da homologação Stripe Sandbox

**Estado:** configuração e roteiro preparados somente no checkout WORK. Nenhuma conta Stripe, chave real, banco persistente, serviço ou infraestrutura foi acessado. O motor financeiro da Missão 17, `stripe==17.1.0` e a API `2025-08-27.basil` permanecem como estão. Esta configuração não autoriza implantação no servidor atual nem cobrança Live.

**Validação local da Missão 19.1:** 270 testes Django executados com `config.settings.test` e SQLite em memória: 258 aprovados, 12 ignorados e zero falhas. O teste JavaScript existente, `makemigrations --check --dry-run`, `pip check`, `manage.py check` com configuração fictícia do Sandbox e `git diff --check` passaram. A integração externa com Stripe Sandbox, PostgreSQL e Redis da futura VM permanece pendente.

## Catálogo aprovado no código

Fonte: `apps/billing/management/commands/init_plans.py` e `docs/BUSINESS_MODEL.md`. Estes são os valores de inicialização aprovados; `init_plans` não sobrescreve alterações administrativas existentes. O catálogo efetivo da futura VM deve ser auditado no banco **isolado** antes dos testes.

| Plano | BRL mensal | BRL anual | USD mensal | Apresentações | Perguntas por apresentação | Participantes por sessão | Histórico |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Free | R$ 0,00 | — | — | 5 | 10 | 30 | 30 dias |
| Pro | R$ 29,90 | R$ 299,00 | US$ 5,99 | 50 | 50 | 100 | 180 dias |
| Premium | R$ 59,90 | R$ 599,00 | US$ 10,99 | ilimitadas comercialmente | 100 | 300 | 365 dias |
| Enterprise | sob consulta | — | — | negociado | negociado | negociado | negociado |

Não há preço anual USD nem checkout para Free/Enterprise. Free inclui Quiz, Enquete, SmartFlow, PIN/QR, pódio/ranking e resultados básicos. Pro adiciona relatórios avançados e exportação PDF/Excel, **ainda não implementados**. Premium adiciona MiVote Express e Prompt Studio implementados; importação em lote implementada, pesquisas avançadas, cores e logomarca ainda planejadas. Gestão institucional e suporte prioritário estão planejados. A janela de histórico é comercial; sua restrição técnica nas consultas ainda está pendente. Pro/Premium são criados não publicados por padrão: publicação exige decisão administrativa explícita na VM de teste.

## VM independente e destinos exclusivos

O operador deve usar uma VM confiável separada, com sistema, usuário de serviço, diretório de código, PostgreSQL e Redis próprios. Não copiar bancos, arquivos de mídia, sessões, segredos ou perfis Stripe de DEV, DEMO, CEO, Preview ou Live. O host da VM deve ter DNS próprio, certificado TLS válido e acesso restrito. O checkout WORK não executa esta etapa.

`config.settings.stripe_sandbox` exige `MIVOTE_STRIPE_SANDBOX_CONFIRM_ISOLATED=1` e variáveis dedicadas `MIVOTE_STRIPE_SANDBOX_HOST`, `MIVOTE_STRIPE_SANDBOX_DJANGO_SECRET_KEY`, `MIVOTE_STRIPE_SANDBOX_DB_PASSWORD`, `MIVOTE_STRIPE_SANDBOX_REDIS_URL`, `MIVOTE_STRIPE_SANDBOX_STRIPE_SECRET_KEY`, `MIVOTE_STRIPE_SANDBOX_WEBHOOK_SECRET` e `MIVOTE_STRIPE_SANDBOX_PORTAL_CONFIGURATION_ID`. Armazená-las fora do Git, com acesso mínimo; não imprimi-las em logs. A confirmação só deve ser definida após a revisão da separação física e lógica pelo operador.

O módulo fixa `mivote_stripe_sandbox_db` / `mivote_stripe_sandbox_user` em PostgreSQL loopback 5432 e Redis autenticado em `127.0.0.1:6383/0`. Usa prefixos Redis exclusivos para Channels, cache e presença, sessões Django no banco dedicado, nomes de cookies exclusivos e estáticos em `.stripe-sandbox-staticfiles/`. O host de retorno, `ALLOWED_HOSTS` e origem CSRF são o host HTTPS dedicado. HTTPS obrigatório, cookies seguros, HSTS sem subdomínios, cadastro público/Google desabilitados e PIX desabilitado. O módulo rejeita chaves `sk_live_`, ambiente Live, variáveis Stripe genéricas, PIX e hosts atuais conhecidos. A verificação somente leitura `validate_stripe_sandbox_connection` confirma a identidade efetiva do PostgreSQL antes de habilitar testes externos. Executar `migrate`, `init_plans` e `collectstatic` **apenas** na VM após backup e ensaio de restauração; nunca apontar settings de sandbox para bancos existentes.

Na VM, após criar o banco e usuário exclusivos e carregar o ambiente protegido, o operador deve executar o preflight de identidade antes das migrations:

```bash
python manage.py shell --settings=config.settings.stripe_sandbox -c "from django.conf import settings; from django.db import connection; from config.stripe_sandbox_safety import validate_stripe_sandbox_connection; validate_stripe_sandbox_connection(settings.SETTINGS_MODULE, settings.DATABASES, connection)"
```

O comando não imprime credenciais nem altera dados. Se falhar, interromper a homologação e investigar o destino; não substituir por um banco existente.

## Vínculo do catálogo com produtos e preços de teste

1. Na conta ou sandbox Stripe **de teste** autorizada futuramente, criar Products para Pro e Premium. Para cada combinação aprovada, criar um Price recorrente com moeda, centavos e intervalo exatos: Pro BRL 2990/mês, BRL 29900/ano, USD 599/mês; Premium BRL 5990/mês, BRL 59900/ano, USD 1099/mês. Não criar anuidade USD nem alterar valores locais.
2. Auditar `Plan`, `PlanPrice`, `Feature`, `PlanFeature`, `is_implemented`, `is_active` e `is_published` na VM. Publicar Pro/Premium apenas para o ensaio autorizado. O cadastro de `StripePriceReference` deve usar `environment=test`, Product ID e Price ID reais do sandbox, moeda, período e valor iguais ao `PlanPrice` local. Um único vínculo atual por preço local; preservar referências antigas ao versionar preços. A validação de Checkout consulta o Price remoto e recusa divergência.
3. Configurar Customer Portal de teste com atualização do meio de pagamento, cancelamento ao fim do período e troca automática de plano desabilitada. Guardar seu `bpc_...` no ambiente da VM. O aplicativo reconsulta a política antes de abrir o Portal.
4. Configurar o evento de webhook na versão de API já fixada. O segredo `whsec_...` da sessão CLI é distinto da chave `sk_test_...`; nunca usar chave Live. Registrar os tipos `checkout.session.completed`, `checkout.session.expired`, `invoice.paid`, `invoice.payment_failed`, `customer.subscription.created`, `.updated`, `.deleted`, `charge.refunded` e `charge.dispute.created`.

## Stripe CLI e HTTPS local na VM

Após autorização e autenticação da CLI **somente no sandbox de teste**, confirmar o contexto selecionado na CLI. No host isolado, encaminhar os eventos snapshot para o endpoint HTTPS local da VM, com resolução do hostname dedicada para o listener local e certificado confiável que corresponda ao hostname:

```bash
stripe listen --events checkout.session.completed,checkout.session.expired,invoice.paid,invoice.payment_failed,customer.subscription.created,customer.subscription.updated,customer.subscription.deleted,charge.refunded,charge.dispute.created --events-from @self --forward-to https://stripe-sandbox.example.invalid/integrations/stripe/webhook/
```

Substituir o hostname de exemplo pelo configurado na VM; confirmar que a resolução local alcança **somente** o listener sandbox. Não usar `--live`, `--latest`, `--skip-verify` ou redirecionamento HTTP. A CLI entrega o segredo de assinatura para o `MIVOTE_STRIPE_SANDBOX_WEBHOOK_SECRET` da VM; mantê-lo fora de shell history, logs e Git. O proxy TLS local da VM deve encaminhar o esquema HTTPS de forma confiável e não deve acessar os proxies dos ambientes atuais. A proteção Cloudflare Access existente permanece intacta. A CLI não substitui o teste de HTTPS/WSS externo nem a revisão de autenticação do host de sandbox. [Referência oficial da CLI](https://docs.stripe.com/cli/listen.md).

## Roteiro de homologação externa

| Cenário | Procedimento e critério de aceite |
| --- | --- |
| Contratação | Usuário de teste com tenant Free, e-mail verificado e preço publicado inicia Checkout hospedado. Confirmar uma tentativa, cliente e assinatura vinculados ao tenant. Retorno do Checkout sozinho não concede Pro/Premium; somente fatura paga conciliada concede vigência. |
| Pagamento aprovado | Usar meio de pagamento de teste autorizado. Conferir `invoice.paid`, fatura e pagamento únicos, `paid_through`, plano e auditoria; comparar centavos/moeda/período ao Price de teste. |
| Pagamento recusado | Usar cenário de recusa de teste. Confirmar evento de falha, ausência de concessão nova, estado de revisão/tentativa coerente e nenhum segundo checkout para resultado incerto. |
| Webhook duplicado e fora de ordem | Reenviar o mesmo evento assinado e entregar eventos da assinatura/fatura em sequência invertida. Confirmar deduplicação pelo ID, reconsulta do estado atual, ausência de segunda concessão e revisão de qualquer conflito. Gatilhos genéricos da CLI não substituem eventos ligados à assinatura real de teste. |
| Renovação | Renovar a assinatura de teste na simulação autorizada. Conciliar nova fatura; `paid_through` avança uma vez, sem reduzir vigência nem duplicar receita. |
| Cancelamento | Solicitar cancelamento no Portal ao fim do período. Confirmar que a vigência paga permanece até o prazo, depois o comando de expiração retoma Free sem apagar apresentações/votos. |
| Expiração | Executar `reconcile_billing --limit 100` na VM em janela controlada; repetir para confirmar idempotência. Simular indisponibilidade da API e verificar que expiração local continua. |
| Conciliação financeira | Comparar no sandbox os IDs, status, moeda e centavos de Checkout, assinatura, fatura e pagamento aos registros locais; revisar eventos `failed`/`review` e divergências de forma manual. Não restaurar banco automaticamente. |
| Indicadores CEO | Comparar MRR/ARR contratados, receita bruta de faturas pagas, ticket médio e vencidos por BRL/USD e sandbox/live. Sandbox não é receita real; não declarar líquido, taxas ou estornos reconciliados como disponíveis. |

Registrar evidências sem payloads, dados de cartão ou segredos. Homologar também concorrência PostgreSQL, assinatura de webhook, CSRF, tenant/IDOR, backup/restauração, TLS e falhas de rede na VM. A CLI pode gerar objetos adicionais ao disparar eventos; usar apenas dados de teste. A ativação comercial Live requer decisão e missão futuras.
