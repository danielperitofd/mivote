# Missão 05 — apresentações persistidas e interface Django

## Decisões

- `Presentation` pertence a um tenant e tem autor; `Question` pertence à apresentação; `Choice` pertence à pergunta. Todas usam UUID. Só `opinion` e `single_choice` são permitidos nesta fase. Quiz exige modelo próprio de resposta correta e não é oferecido.
- Uma apresentação é um rascunho reutilizável. “Pronta” valida ao menos uma pergunta com 2 a 6 alternativas; editar perguntas ou alternativas retorna ao estado rascunho. Não existe sessão imutável ainda.
- Ordens são únicas por pai. Serviços usam transação, bloqueio do pai e atualização em duas passagens para evitar colisões transitórias. A migração `presentations.0001_initial` é nova e reversível; migrações anteriores não foram alteradas.
- Views resolvem o tenant pela associação ativa e pelo `active_tenant_id` da sessão, usando `tenant_for_user`. IDs de apresentação, pergunta e alternativa são sempre buscados pela cadeia de pais autorizada. Papéis owner/admin/presenter escrevem; analyst apenas lê. CEO não recebe acesso ao conteúdo do tenant automaticamente.
- O editor usa formulários POST com CSRF e redirecionamento após salvar. A prévia mostra o conteúdo salvo da pergunta selecionada; não afirma salvamento instantâneo. Exclusões pedem confirmação em GET e executam somente em POST.
- O Design System é servido de `static/` e os templates compartilham layouts para público, autenticado, editor, participante, telão e CEO. `prototype/` permanece intocado como referência. Nenhum JavaScript de voto ou SmartFlow demonstrativo foi transportado à aplicação.

## Critérios de aceite e evidência

- CRUD, duplicação, ordem, validação, método HTTP, CSRF, isolamento entre tenants, IDOR aninhado, associação suspensa, papel analyst, acesso anônimo e telas principais são cobertos por `tests/test_presentations.py`.
- Testes de concorrência em PostgreSQL estão em `tests/test_postgresql_presentations.py`, preparados para banco de homologação dedicado. São ignorados no SQLite e não foram executados em PostgreSQL nesta missão.
- Executar somente com `DJANGO_SETTINGS_MODULE=config.settings.test` para a suíte SQLite. Verificar `manage.py check` e `makemigrations --check --dry-run` antes de integrar ao ambiente DEV PostgreSQL.

## Limites e riscos

- A migração ainda precisa ser ensaiada em PostgreSQL exclusivo, com revisão do plano e rollback, mediante autorização própria. A suíte SQLite não reproduz bloqueios `SELECT FOR UPDATE`.
- O aplicativo não oferece sessões, votos, elegíveis, PIN, QR, WebSocket, SmartFlow, relatórios ou faturamento. A landing e a navegação os identificam como planejados. O painel CEO é apenas placeholder e exige staff **e** superuser.
- O título e as alternativas iniciais da nova pergunta são ponto de partida editável; conteúdos definitivos são responsabilidade do usuário. Não há dados de clientes ou métricas fictícias nas telas Django.
- Homologar visualmente em navegador as larguras de referência e WCAG 2.2 AA antes de publicação. Confirmar SMTP, OAuth real, rate limiting e política LGPD antes de cadastro público.

## Homologação local segura

```bash
DJANGO_SETTINGS_MODULE=config.settings.test .venv/bin/python manage.py check
DJANGO_SETTINGS_MODULE=config.settings.test .venv/bin/python manage.py makemigrations --check --dry-run
DJANGO_SETTINGS_MODULE=config.settings.test .venv/bin/python manage.py test tests
```

Para usar o DEV com PostgreSQL, aguardar autorização para revisar e aplicar somente a nova migração no banco DEV dedicado. Não usar o banco de produção nem o banco de testes PostgreSQL sem autorização explícita. A rota inicial é `/`; após autenticação e confirmação, `/workspace/` define o tenant ativo e expõe o dashboard e `/presentations/`.
