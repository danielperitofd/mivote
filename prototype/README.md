# MiVote 3.0 — protótipo visual

Abra `index.html` diretamente no navegador local. Todas as páginas usam arquivos relativos e não exigem servidor ou serviço externo.

## Navegação e dados

- Landing: `index.html`; apresentador: `dashboard.html`, `editor.html`, `live.html`, `results.html`; planos: `pricing.html`; participante: `participant.html`; telão: `stage.html`; conceito administrativo separado: `ceo.html`.
- Todos os nomes, datas, números, PIN `482913`, gráficos, resultados e planos são demonstrativos. Não há clientes, instituições, receitas ou preços reais.
- O rascunho de perguntas usa `sessionStorage` da aba. O controle ao vivo, o participante e o telão são simulações locais independentes; abrir dois dispositivos ou abas não cria uma sessão sincronizada. O QR é ilustrativo e a URL textual/PIN permite explorar o fluxo local.
- O CSV contém somente valores fictícios da pergunta selecionada. A alternância mensal/anual muda apenas o rótulo da proposta comercial.

## Componentes

- `assets/css/design-system.css`: tokens e grid base.
- `assets/css/components.css`: botões, formulários, badges, tabelas, navegação, modal e feedback.
- `assets/css/pages.css`: landing e shell visual aprovado do dashboard.
- `assets/css/editor.css`: editor de três painéis aprovado.
- `assets/css/extended.css`: composição das telas restantes, reutilizando o shell, ícones SVG embutidos e componentes acima.
- `assets/js/demo.js`: interações locais; nenhuma chamada de rede ou autenticação.

## Incompleto por decisão de escopo

- Duplicação e reordenação de perguntas; modelos reutilizáveis; configuração de sessão e regras de elegibilidade.
- Sincronização em tempo real, reconexão, QR funcional, votos persistentes, apuração, controle concorrente e SmartFlow no servidor.
- Cadastro e autenticação nesta camada estática; autorização CEO, equipes, limites comerciais, assinaturas e checkout.
- Conteúdo jurídico, preços, limites, prova social e métricas reais dependem de decisões e validações próprias.

Antes da integração Django, validar em navegador a adaptação em 1366×768, 1440×900, 1920×1080, 768, 360, 390 e 430 px, inclusive altura útil, rolagem horizontal, contraste, foco e uso por teclado. O protótipo não substitui testes de isolamento de tenant, IDOR, CSRF, concorrência e acessibilidade da implementação real.
