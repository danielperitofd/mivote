# MiVote Express · MIVOTE-IMPORT-V1

**De um texto a uma apresentação interativa.** MiVote Express é um recurso Premium de importação estruturada. A criação manual permanece disponível. O acesso é verificado no backend pela feature `bulk_question_import` em `PlanFeature` ou por concessão explícita `TenantFeatureGrant`. O plano Free não recebe a feature globalmente. O comando `enable_demo_express` pode concedê-la a um workspace demonstrativo específico, somente com `config.settings.demo` e identidade PostgreSQL DEMO verificada.

## Fluxo

1. Cole texto ou envie `.txt`/`.md` em UTF-8 (BOM e quebras Windows/Linux aceitos).
2. Veja a prévia e revise em lote título, descrição, perguntas, alternativas e gabarito do Quiz.
3. Confirme para salvar como rascunho e abrir o editor.

A prévia não grava dados. A confirmação revalida o texto original, a assinatura da prévia e todas as edições no servidor. A assinatura vincula usuário, tenant, destino e conteúdo; expira em 20 minutos. Um recibo transacional impede reenvio duplicado da mesma confirmação, inclusive entre processos. Importação para apresentação existente exige confirmação específica, preserva perguntas existentes, acrescenta as novas e atualiza título/descrição. Sessões já criadas mantêm seus snapshots.

## Formato

```text
MIVOTE-IMPORT-V1
MODE: QUIZ
TITLE: Fundamentos de Redes
DESCRIPTION: Questionário introdutório

---QUESTION---
TEXT: O que significa IP?
CHOICE: Internet Protocol
CHOICE: Internal Process
CORRECT: 1
---END---
```

`MODE` aceita `QUIZ` ou `SURVEY`. Cada bloco exige `TEXT` e 2 a 6 linhas `CHOICE`. `CORRECT` é o índice da alternativa, começando em 1; é opcional no Quiz e proibido em Survey. Quiz sem gabarito fica pendente no editor e não pode ser marcado como pronto. Linhas em branco são ignoradas; campos desconhecidos, repetidos, blocos incompletos e índices inválidos são rejeitados com erro contextual. O formato usa uma linha por campo e não suporta quebras dentro de título, descrição, enunciado ou alternativa.

Os limites iniciais são 256 KiB, 100 perguntas por importação e seis alternativas por pergunta. O limite efetivo do plano ou da concessão do tenant também é aplicado ao total de perguntas da apresentação. Título, descrição, enunciados e alternativas respeitam os limites dos models. TXT e MD são tratados como texto simples; HTML e scripts não são executados e a prévia usa escape do Django.

## Prompt Studio

O Prompt Studio gera instruções no navegador a partir de tema, modalidade, público, quantidades, complexidade, opção de gabarito e uso exclusivo de documentos fornecidos à IA. A geração não chama APIs de IA nem envia esses campos ao MiVote. Os links externos abrem ferramentas em outra aba; o usuário decide o que colar nelas. Modelos TXT locais acompanham ambas as modalidades.

## Operação e rollback

As migrations `billing.0002_tenantfeaturegrant` e `presentations.0003_importreceipt` criam tabelas novas; não alteram dados existentes. Antes de aplicá-las em qualquer ambiente, faça backup e use a rotina de implantação autorizada. O rollback do código exige reverter o acesso à interface; reverter migrations após importações requer avaliar os recibos existentes e a concessão do tenant. `init_plans` registra a feature para Premium sem publicar preços ou limites comerciais definitivos. Para homologação DEMO, após migrations e com settings DEMO, execute `python manage.py enable_demo_express <UUID_DO_TENANT>`; o comando rejeita settings e banco diferentes de DEMO. Esta documentação não autoriza execução automática no banco.
