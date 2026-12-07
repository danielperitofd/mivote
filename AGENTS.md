# MiVote 3.0 — instruções permanentes

Este repositório evolui para Django 5.2 LTS e PostgreSQL próprio. Consulte `docs/PROJECT_SPEC.md`, `docs/DESIGN_SYSTEM.md`, `docs/ROADMAP.md` e `docs/REPOSITORY_AUDIT.md` antes de implementar.

## Regras de trabalho

- Trabalhe somente na branch `mivote-3.0-django`. Confirme branch e status antes de editar; se não puder confirmar, pare antes de qualquer implementação.
- Preserve a versão anterior até homologação e aprovação expressa de migração. Não faça push, merge, publicação ou alteração em outros projetos sem autorização.
- Nunca use `sudo`, reinicie serviços, altere Nginx ou Cloudflare, modifique bancos existentes, instale pacotes globalmente ou execute comandos destrutivos por iniciativa própria.
- Esta etapa autoriza apenas documentação. Implementação funcional exige aprovação expressa do proprietário.
- Registre fatos observados separadamente de hipóteses. Não atribua ao código local características vistas apenas no GitHub.

## Arquitetura e segurança

- Django é a fonte de regras de negócio. PostgreSQL é a fonte de verdade de sessões e votos; Redis serve para comunicação e tarefas auxiliares.
- Todas as consultas de dados de clientes devem ser limitadas ao tenant no backend. Exija testes de isolamento, inclusive IDOR e acesso cruzado.
- Use transações, restrições únicas e idempotência para votos, eventos e webhooks. Não confie em controles de frontend para permissões ou limites comerciais.
- Aplique menor privilégio, CSRF, validação de entrada e saída, cookies seguros, HTTPS, rate limiting, auditoria de ações sensíveis e minimização de dados.
- Nunca grave segredos no Git. `.env.example` deve conter apenas nomes e valores fictícios. Não exponha dados sensíveis em logs, diffs ou respostas.
- Faça mudanças pequenas, migrações reversíveis, testes relevantes e revisão de segurança antes de cada entrega.

## Produto e interface

- Planos, preços, limites e recursos devem ser configuráveis no backend. Não apresente referências comerciais como preços aprovados.
- Prova social depende de verificação institucional e autorização explícita de uso da marca.
- Use o design system centralizado e WCAG 2.2 AA como referência. Apresente mockups de alta fidelidade antes de implementar definitivamente interfaces.
- Novas interfaces devem reutilizar os componentes e padrões aprovados em `docs/DESIGN_SYSTEM.md` e no protótipo, especialmente a landing, o dashboard e o editor. Evite implementações visuais isoladas e regras CSS conflitantes.
- Não invente clientes, métricas, depoimentos ou recursos já disponíveis.

## Entrega

- Documente decisões, dependências, critérios de aceite, riscos e testes. Relate git diff e git status sem expor segredos.
- Antes de qualquer implantação, avalie a infraestrutura existente e o impacto sobre os demais sistemas.
