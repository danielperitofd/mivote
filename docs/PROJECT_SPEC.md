# Especificação do MiVote 3.0

**Estado:** especificação inicial, com partes históricas; consulte `PRODUCTION_READINESS.md` para a situação funcional atual. Identidade institucional oficial: MiVote · Meu Voto Inteligente. Domínio conhecido: `mivote.miroutepe.com.br`. Esta especificação distingue o MVP remoto examinado da versão planejada; o complemento da auditoria local consta em `REPOSITORY_AUDIT.md`.

## 1. Objetivo e papéis

Criar SaaS independente do Supabase para apresentadores organizarem enquetes e participantes responderem por PIN ou QR sem cadastro obrigatório. Papéis: CEO global único; proprietário do tenant; membros de equipe com permissões explícitas; participante pseudônimo por sessão. Cada conta de apresentador elegível recebe tenant pessoal Free uma única vez, mesmo com repetição de cadastro/callback. Preparar organizações sem torná-las requisito da primeira entrega.

## 2. Estado atual versus proposto

| Área | Evidência no `main` remoto | MiVote 3.0 proposto |
| --- | --- | --- |
| Stack | HTML/CSS/JS estático, Supabase, SQL RPC, CDN | Django 5.2 LTS, templates, PostgreSQL próprio; ASGI/Channels/Redis conforme fase |
| Conta | E-mail/senha Supabase; entrada anônima | Allauth, confirmação, recuperação, reenvio, Google OAuth, sessões e perfil |
| Tenant | Criação pelo superadmin, membros com três papéis | Tenant pessoal automático e idempotente; equipes; CEO separado |
| Enquete | Sala e perguntas de escolha única em JSONB | Banco reutilizável de enquetes, editor, duplicação, organização e sessões independentes |
| Participação | PIN/QR, lobby, voto, resultados, telão, CSV | Mesmo fluxo em Django; SmartFlow, reconexão e tipos adicionais por fases |
| Comercial | Sem evidência de planos ou pagamentos | Catálogo, limites, assinatura, cupons, Event Pass, faturamento e CEO |

Detalhes da evidência e limites da auditoria estão em `REPOSITORY_AUDIT.md`.

## 3. Arquitetura proposta

- Django modular por domínio: `accounts`, `tenants`, `polls`, `sessions`, `participation`, `billing`, `analytics`, `platform`, `audit`. Separar serviços de domínio de views/templates e consumidores WebSocket.
- PostgreSQL 127.0.0.1:5432 como fonte de verdade. Banco e usuário propostos `mivote_db` e `mivote_user`, sujeitos à inspeção e criação autorizada em fase futura. Chaves estrangeiras, índices compostos por tenant e restrições únicas para integridade.
- Daphne/ASGI na porta interna 8082; Nginx e Cloudflare Tunnel existentes só após aprovação de publicação. Channels e Redis para difusão de eventos, presença transitória e tarefas auxiliares; votos e estado de sessão persistidos no PostgreSQL.
- Celery apenas quando tarefas assíncronas justificarem fila durável (e-mail, relatórios, cobrança, IA). DRF apenas para APIs necessárias. Chart.js para gráficos, com alternativa textual.
- Decidir systemd versus Docker após inventário de memória, isolamento, rede, backups e operação dos demais serviços. Não tocar Nginx, Cloudflare ou serviços nesta etapa.
- Configuração por ambiente; `.env.example` sem segredos; privilégios mínimos para processo e banco; backup externo criptografado e restauração testada.

## 4. Domínio e isolamento

Entidades principais: usuário; tenant; associação/papel; plano; recurso/limite; assinatura; cupom; Event Pass; enquete; pergunta; alternativa; sessão; participante; resposta; evento de sessão; pagamento; auditoria; candidatura de marca institucional; autorização de uso de marca. `tenant_id` obrigatório nos dados privados. Toda busca por ID deve escopar tenant e permissão no backend. CEO usa autorização global distinta e auditada; acesso global não implica participação silenciosa em tenants.

Uma enquete é modelo reutilizável; sessão referencia versão imutável da enquete para preservar histórico. Perguntas e alternativas têm IDs estáveis, ordem e tipo. Votos são ligados a sessão, pergunta e participante, com unicidade coerente com o tipo. Sessões possuem estados e revisão monotônica. Transições e contagem de elegíveis ocorrem sob transação e bloqueio apropriado.

Participação sem conta usa identidade de sessão assinada e rotacionável, expiração, controle de abuso e recuperação segura por token; não prometer unicidade por pessoa física. Definir retenção e exclusão de dados conforme LGPD antes de coletar informações adicionais.

## 5. Requisitos funcionais

**Conta:** cadastro e-mail/senha, confirmação, reenvio, recuperação, perfil, gestão de sessões, Google OAuth 2.0 com callback `https://mivote.miroutepe.com.br/accounts/google/login/callback/`. Vinculação Google a conta existente só com prova de titularidade. Provisionamento de tenant Free idempotente após elegibilidade.

**Enquetes e sessões:** criar, editar e duplicar enquetes; biblioteca organizada; sessão independente com PIN único, QR, lobby, controle de apresentador, telão, votação mobile, resultados e histórico. Começar com escolha única e expandir para múltipla, sim/não, escalas, aberta, nuvem de palavras, quiz, pontuação e ranking. Relatórios CSV/PDF e gráficos acessíveis.

**SmartFlow:** modos manual e automático; avanço após todos os elegíveis votarem ou cronômetro; política explícita para desconectados e participantes tardios; reconexão; avanço manual autorizado; encerramento automático; resultados por pergunta ou ao fim. Eventos trazem chave idempotente e revisão; concorrência é resolvida no PostgreSQL. Reenvio de voto não duplica registro nem dispara segundo avanço.

**Profissional:** importação, modelos, IA com cotas, analytics, exportações, cores, logo e remoção de marca conforme plano. IA exige origem, custo, moderação, consentimento e revisão humana das perguntas geradas.

**CEO:** painéis de usuários, tenants, planos, recursos, limites, assinaturas, pagamentos, cupons, Event Pass, MRR/ARR, conversão, cancelamento, monitoramento, auditoria e configurações. Métricas financeiras devem declarar janela, moeda, estado de pagamento e método de cálculo.

**Prova social:** coletar instituição apenas voluntariamente; registrar verificação de vínculo, autorização explícita de uso da marca, escopo, duração e revogação. Publicar somente autorização vigente. Cadastro de funcionário não confirma a empresa como cliente.

## 6. Comercial

Planos Free, Pro, Premium, Event Pass e Enterprise futuro. Referências não aprovadas: Free R$ 0; Pro R$ 39,90/mês ou US$ 6,99/mês; Premium R$ 79,90/mês ou US$ 13,99/mês; Pro anual R$ 359,90; Premium anual R$ 719,90; Event Pass a partir de R$ 19,90. Valores, moedas, periodicidade, limites e recursos são dados versionados no backend, alteráveis pelo CEO com trilha de auditoria. Frontend só apresenta catálogo publicado. Mudanças de plano não alteram retroativamente contrato vigente sem política aprovada.

Gateway, impostos, moeda de cobrança, webhooks e regras de reembolso ainda precisam de decisão. Webhooks exigem assinatura, idempotência, registro de evento, reconciliação e proteção contra replay.

## 7. Segurança, privacidade e operação

Exigir CSRF, autoescape e CSP planejada, validação de uploads, SQL parametrizado/ORM, rate limiting por IP/conta/PIN, cookies `Secure`/`HttpOnly`/`SameSite`, HTTPS, OAuth state/nonce, permissões de backend e auditoria de operações sensíveis. Logs não carregam tokens, senhas, respostas abertas pessoais ou payload integral de pagamento. Política LGPD: finalidade, base legal, minimização, retenção, exportação e exclusão. Testes de isolamento, IDOR, concorrência, duplicidade, fluxo de cobrança, recuperação e restauração são gates de entrega.

## 8. Experiência e aceitação

Seguir `DESIGN_SYSTEM.md`; mockups de alta fidelidade e validação do proprietário antecedem interfaces definitivas. Nenhum recurso deve aparecer como disponível antes de estar implementado e testado. A versão anterior permanece acessível até homologação, reconciliação de dados e aprovação do corte.
