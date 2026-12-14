# MiVote 3.0 — auditoria de preparação para produção

> Missão 17: a estrutura de assinaturas e pagamentos foi implementada no checkout DEV, com Stripe desabilitada por padrão. `stripe==17.1.0` está fixado, mas a sandbox não conseguiu baixar o SDK oficial; chamadas reais não foram validadas. A migration `billing.0006`, concorrência PostgreSQL, webhooks sandbox, Portal, reconciliação periódica e política de estornos/tributação exigem ensaio antes de qualquer habilitação. O pipeline atual bloqueia mudança de dependências e não deve ser contornado. Ver `PAYMENT_ENGINE.md` e `STRIPE_SETUP.md`.

> Missões 12–12.2: liveness/readiness, heartbeat persistente, logs estruturados e settings PROD restritivas preparados no DEV. O pipeline DEMO foi endurecido com parada dos escritores, manutenção HTTP verificada, backup válido como gate, role/DB de restauração separados e bloqueio de mudanças de dependências. Foi apenas simulado; instalação do helper protegido e homologação real de backup/restauração continuam pendentes. A migration `core.0001_initial` depende de aplicação autorizada. Infraestrutura confiável, SMTP/Google, WSS/Redis e carga reais continuam gates de produção. Ver `OPERATIONS.md` e `OBSERVABILITY.md`.

**Data:** 2026-12-12. **Checkout auditado:** `mivote-3.0-django`, `d1f20db` antes das alterações desta missão. **Identidade institucional:** MiVote · Meu Voto Inteligente. O slogan próprio do MiVote Express permanece “De um texto a uma apresentação interativa”.

## Escopo e nível de evidência

Esta é uma auditoria de código, templates, testes e documentação no DEV. Não houve acesso a bancos persistentes, credenciais, infraestrutura ativa ou instalação DEMO. O proprietário relatou uma competição online com quatro participantes simultâneos, votos, pontuação, ranking e resultados individuais; esse relato é evidência de uso, mas esta auditoria não observou logs, métricas nem clientes reais dessa execução. Nesta missão, `manage.py test tests --settings=config.settings.test` executou 146 testes: 138 aprovados e 8 ignorados. `check`, `makemigrations --check --dry-run`, `node --check` nos JavaScript estáticos e `git diff --check` passaram. Testes SQLite e simuladores não certificam PostgreSQL concorrente, Redis entre processos, TLS/WSS, Cloudflare, e-mail transacional nem experiência em celulares reais. O servidor atual tem problemas conhecidos de integridade de permissões do Ubuntu e **não é destino comercial confiável**.

**Legenda:** “testada” indica testes automatizados locais; “não homologada” indica implementação sem validação operacional suficiente; “parcial” indica lacuna funcional conhecida. A coluna de bloqueio considera a publicação comercial, não a demonstração restrita.

| Área | Classificação | Evidência observada e lacuna | Bloqueia produção comercial? |
| --- | --- | --- | --- |
| Cadastro e autenticação local | Implementada e testada | Allauth, confirmação obrigatória, política de cadastro controlada por settings e testes de conta/tenant. SMTP real e política de convite público não homologados. | Sim, até ensaio de entrega e recuperação de e-mail. |
| Login Google | Implementada, mas não homologada | Adapter limita associação e cadastro automático; testes simulam retorno do provedor. OAuth real, consentimento, callbacks e operação em domínio definitivo pendentes. | Condicional: pode permanecer desativado no lançamento. |
| Recuperação de senha | Implementada parcialmente | Rota e template Allauth existentes; entrega de e-mail real e fluxo ponta a ponta não demonstrados. | Sim, se contas locais forem liberadas. |
| Onboarding e workspace pessoal | Implementada e testada | Provisionamento transacional do Free e membership de proprietário; testes de suspensão, integridade e reentrada. UX e e-mail reais ainda requerem ensaio. | Condicional. |
| Isolamento multi-tenant | Implementada e testada | Consultas de apresentação e sessão autorizadas no backend; testes IDOR, membership suspensa e acesso cruzado. Concorrência PostgreSQL de todos os fluxos não reexecutada nesta missão. | Sim, até homologação de segurança em ambiente final. |
| Quiz competitivo | Implementada e testada | Testes locais de dez perguntas/três clientes, pontuação, prazo, correção, pódio e ranking; proprietário relata quatro participantes online. Não houve inspeção independente dessa sessão. | Não como recurso isolado; depende da plataforma operacional. |
| Enquetes de opinião | Implementada e testada | CRUD, sessão, voto, resultados e testes de regressão; sem relatório analítico avançado. | Não para escopo básico. |
| SmartFlow | Implementada e testada | Elegibilidade congelada no PostgreSQL, transições com lock, testes de último voto, ausência de elegíveis e idempotência. Cenários de carga e falha Redis ainda não certificados no ambiente final. | Sim, até ensaio operacional. |
| WebSocket e fallback HTTP | Implementados, mas não homologados no destino comercial | Channels/ASGI, grupos por audiência, origem validada, testes de protocolo/autorização e fallback HTTP. WSS real por proxy/Cloudflare, reconexão móvel e entrega entre processos requerem evidência. | Sim. |
| Temporizadores | Implementados, mas não homologados no destino comercial | Deadline persistido e comando `process_live_deadlines`; modelo de timer de 1 s no repositório. Cadência, sobreposição, atraso e retomada após restart dependem do executor operacional. | Sim para Quiz automático. |
| Ranking, pontuação e desempates | Implementados e testados | 1.000 pontos por acerto, tempo medido no servidor, ordenação por pontos/velocidade e empates explícitos; testes locais. Falta ensaio de concorrência e observação da apresentação em escala. | Condicional. |
| MiVote Express | Implementado e testado | Parser, revisão em lote, feature no backend, recibo idempotente, transação e testes de limites, XSS e isolamento. Upload e revisão em navegador real ainda pendentes. | Não se ficar restrito a tenants autorizados; sim para venda do recurso. |
| Prompt Studio | Implementado parcialmente | JavaScript local, sem API, gera instruções com teto de 100 perguntas, 2–6 alternativas e até 240 caracteres por enunciado. Não garante que a IA externa respeite 256 KiB, título de 120, descrição de 1.000 ou saída válida; parser é a barreira final. | Não para uso assistido; melhorar antes de promessa comercial automatizada. |
| Relatórios | Implementados parcialmente | Relatório de Quiz por sessão/apresentação e métricas com formato de tempo; área geral `/resultados/` é placeholder. Exportação/relatórios avançados não comprovados como funcionais no Django. | Condicional ao escopo comercial anunciado. |
| Planos, features e limites | Implementados parcialmente | Catálogo Free/Pro/Premium, `PlanFeature` e concessão por tenant no Express. Não há catálogo comercial aprovado nem enforcement geral de cotas por plano/sessão. | Sim para lançamento pago. |
| Administração CEO | Não implementada como produto | `/ceo/` é placeholder protegido por superusuário; Django Admin existe, mas não substitui console executivo/auditoria comercial. | Condicional ao modelo operacional; não anunciar como disponível. |
| Assinaturas e pagamentos | Não implementados | Sem checkout, cobrança, webhooks ou gestão de assinatura comercial. | Sim para monetização. |
| Landing comercial | Implementada parcialmente | Landing, recursos, casos de uso, CTA, FAQ e preços em definição; sem prova social inventada. Conteúdo, termos comerciais e disponibilidade precisam aprovação; a seção de recursos ainda chama SmartFlow de “Planejado”, embora o backend já o implemente. | Sim para publicação comercial. |

## Experiência do usuário — observações de código

- **Responsividade:** há CSS Grid, Flexbox, media queries e container queries para editor, Quiz e relatórios. Há tratamento explícito de larguras estreitas, tabelas em blocos e preferência por movimento reduzido. Não foi feita inspeção visual contínua nem verificação de overflow em navegador nesta missão.
- **Apresentador e participante:** dashboard, editor, central, lobby, telão, pergunta, confirmação e ranking possuem templates distintos. Sala do participante usa controles de toque e estados de espera; o status informa tempo real, HTTP ou reconexão. Texto e layout em iPhone/Android reais ainda precisam ser homologados.
- **Mensagens e erros:** formulários e transições retornam feedback; há estados vazios. No `MIVOTE-IMPORT-V1`, erros de `TEXT`/`CHOICE` informam linha, mas não trazem sempre o número ordinal da pergunta. A revisão em lote informa pergunta; padronizar ambos antes de declarar erro plenamente contextual.
- **Navegação e ações:** sidebar mobile e botões condicionados por permissão estão no código; não houve teste manual de teclado, foco, leitores de tela ou sequência de abas nesta missão.
- **Números e tempo:** `quiz_duration` limita duas casas decimais e usa vírgula decimal. Pontuação e contagens inteiras ainda aparecem diretamente em alguns templates, sem separador de milhar brasileiro; revisar antes de escala maior.
- **PIN/QR:** links e QR locais existem; funcionamento por celular externo exige URL HTTPS correta, acesso público específico do participante e teste com múltiplos navegadores.
- **Prompt Studio:** inclui instrução de 240 caracteres por pergunta e 120 por alternativa, mas a instrução não é validação. Não explicita no prompt os tetos de 256 KiB, 120 caracteres para título e 1.000 para descrição; a validação do parser e dos models permanece obrigatória.

## Segurança, operação e bloqueadores

1. **Infraestrutura confiável:** migrar para Ubuntu/VPS íntegro com usuário de serviço isolado, privilégios mínimos e banco/Redis próprios. HTTPS ou Cloudflare Access não compensam permissões comprometidas no host atual. Não copiar sessões, bancos ou credenciais da demonstração.
2. **Fronteira pública:** manter apresentadores e administração sob autenticação; liberar futuramente só os caminhos de participante documentados em `PARTICIPANT_ACCESS.md`, estáticos necessários e WSS de participante. Testar a precedência real das políticas Cloudflare Access; não aplicar Bypass amplo nem expor `/live/`, `/workspace/` ou `/ws/live/`.
3. **WSS/Redis/prazos:** ensaiar handshake e eventos através do proxy HTTPS, channel layer entre processos, expiração e reconexão, fallback HTTP e executor de deadlines em restart. `health/` só prova resposta HTTP do processo, não saúde de PostgreSQL/Redis/scheduler.
4. **Rate limiting atrás de proxy:** ingresso limita navegador e peer; WebSocket limita peer amplo e identidade autorizada. O peer pode ser loopback do proxy. Não confiar indiscriminadamente em `X-Forwarded-For`/`CF-Connecting-IP`; estabelecer cadeia confiável, regras de borda e testes de abuso distribuído. Dimensionar limite de participantes e conexões por sessão.
5. **Autorização e conteúdo:** manter tenant e membership no backend, CSRF em POST, origem WSS validada, identidade anônima vinculada à sessão, snapshots, constraint de voto único e transições atômicas. Testar tentativa de obter gabarito antes da correção em HTML, JSON, eventos e telão no ambiente final. Importação TXT/MD é texto simples com 256 KiB/100 perguntas e escape de template; testar carga e comportamento com entrada adversarial.
6. **Dados e conformidade:** definir base legal, aviso de privacidade, política de retenção e exclusão para apelidos, identificadores e respostas; documentar acesso a resultados e exportação. Termos e política pública precisam revisão jurídica antes de clientes reais.
7. **Segredos, logs e recuperação:** segredos fora do Git, rotação e separação por ambiente, logs sem cookies/PIN/tokens/votos individuais, backups cifrados com restauração ensaiada em banco isolado, rollback de código e plano explícito para migrations e votos recebidos após o backup. O pacote `BETA_DEPLOYMENT.md` é preparação, não prova de execução.
8. **Comercial:** aprovar planos, preços, cotas, termos, meios de pagamento e recursos anunciados. Cobrança e assinaturas não existem; não anunciar CEO completo ou relatórios avançados como disponíveis.
9. **Capacidade:** criar cenários de carga com conexões WSS, três ou mais tenants, bursts de ingresso/voto, últimos votos simultâneos, queda de Redis e retomada; estabelecer metas e observabilidade antes de abrir o produto.

## Dependências e ordem recomendada

1. **Missão 12 — infraestrutura segura e observabilidade:** VPS/Ubuntu confiável, banco e Redis segregados, TLS/WSS, SMTP, backups/restauração, logs mínimos e preflight. Primeiro gate, sem clientes reais.
2. **Missão 13 — homologação ponta a ponta e carga:** navegadores/celulares reais, caminhos públicos de participante, quatro ou mais clientes independentes, WSS/fallback, timer, concorrência PostgreSQL, isolamento entre tenants, recuperação após restart e testes de acessibilidade/responsividade. Registrar evidências e métricas.
3. **Missão 14 — privacidade e operação:** termos, retenção/exclusão, gestão de incidentes, suporte, auditoria e rollback ensaiado.
4. **Missão 15 — catálogo comercial:** aprovação do proprietário para preços/cotas/recursos; implementar enforcement de limites e assinaturas/pagamentos somente após definição. Completar relatórios e CEO apenas conforme escopo aprovado.
5. **Publicação gradual:** piloto privado em infraestrutura íntegra, monitorar e corrigir; publicação comercial somente após todos os gates relevantes.

## Critérios objetivos de aceite para produção

- Ambiente isolado em host íntegro; `DEBUG=False`, cookies Secure/HttpOnly, HTTPS/WSS, hosts/origens explícitos, segredo e usuários de banco/Redis separados; acesso direto à origem bloqueado.
- Testes SQLite, PostgreSQL isolado e integração Redis aprovados; nenhuma migration pendente; backup e restauração em banco separado demonstrados com tempo de recuperação medido.
- Fluxo completo com pelo menos quatro celulares/navegadores independentes: ingresso por PIN/QR sem conta, WSS estável, fallback HTTP, voto único, correção sem vazamento prévio, ranking/empates e término automático. Repetir com perda/reconexão de rede e reinício do processo.
- Testes de acesso cruzado e suspensão de membership negam operações privadas; caminhos de participante ficam públicos somente onde necessário, e rotas de apresentador/CEO seguem protegidas no Access e no Django.
- Executor de prazos processa deadlines vencidos de forma idempotente e dentro de latência aprovada pelo proprietário sob carga definida; alarmes cobrem falha de processo, Redis, banco e backlog de deadlines.
- Carga máxima alvo, cotas e SLO de disponibilidade/latência aprovados e ensaiados; sem perda ou duplicação de voto em cenários concorrentes.
- E-mails de confirmação/recuperação entregues; Google OAuth validado se habilitado. Termos, privacidade, retenção e suporte aprovados; conteúdo comercial corresponde apenas a recursos disponíveis e preços aprovados.
- Revisão visual e de acessibilidade em smartphones, tablet e desktop, incluindo viewport estreita, foco por teclado, contraste, números pt-BR e estados de erro/reconexão, sem rolagem horizontal indevida.

**Conclusão:** o núcleo interativo é funcional e possui testes locais relevantes; o lançamento comercial permanece bloqueado pelas evidências operacionais ausentes, pela infraestrutura atual e pelas decisões comerciais/privacidade pendentes. Esta missão não realizou implantação nem alterou proteção ativa.
# Atualização da Missão 13

A jornada de novos clientes está implementada no checkout DEV: cadastro com nome, confirmação Allauth, onboarding persistente, área Minha conta e boas-vindas no workspace. O cadastro público continua desabilitado por padrão e a DEMO não foi alterada. A migration `accounts.0002_customerprofile` exige plano de aplicação e backup antes de qualquer implantação. Abertura comercial permanece bloqueada por aprovação de termos/privacidade, entrega SMTP real, homologação OAuth se habilitado, testes visuais e de concorrência em infraestrutura confiável. Ver `CUSTOMER_JOURNEY.md`.
# Atualização da Missão 14

O catálogo comercial e as cotas foram implementados no checkout DEV, com preços decimais independentes por moeda/período, concessões por tenant e trilha administrativa. Os valores aprovados não constituem checkout nem homologação de capacidade de 30/100/300 participantes. A implantação exige backup, aplicação autorizada das migrations `billing.0003` e `live_sessions.0006`, execução controlada de `init_plans`, conferência dos direitos de cada tenant e testes concorrentes PostgreSQL. A janela de acesso ao histórico ainda não é aplicada em consultas. Ver `BUSINESS_MODEL.md`.

## Atualização da Missão 15

O CEO Command Center foi implementado no checkout DEV com autorização staff + superusuário, indicadores persistidos, intervenções comerciais transacionais e auditadas e fluxo de prova social sem publicação automática. A área financeira exibe preços do catálogo e identifica receita, assinaturas e inadimplência como indisponíveis. A migration `billing.0004` é aditiva. Permanecem pendentes: homologação PostgreSQL, desempenho das agregações sob volume, validação visual real, reprocessamento integral dos uploads institucionais, comprovação da autorização de marca, integração financeira e infraestrutura íntegra para produção comercial. Ver `docs/CEO_COMMAND_CENTER.md`.

## Atualização da Missão 16

A landing comercial foi implementada no DEV com catálogo publicado, CTA condicionado ao cadastro e Try MiVote local. A prova social passou a exigir logo reprocessada; a migration `billing.0005` torna imagens legadas privadas até reenvio e nova validação. `Pillow==13.0.0` está fixada e exige instalação controlada em release futuro. A indexação segue bloqueada por padrão. Revisão visual/acessibilidade em navegador, instalação da dependência no release, ensaio de migration, autorização institucional vigente, SMTP/OAuth e infraestrutura íntegra continuam bloqueadores para lançamento. Ver `docs/COMMERCIAL_LANDING.md`.
