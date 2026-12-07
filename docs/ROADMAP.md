# Roadmap incremental — MiVote 3.0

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
