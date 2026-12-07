# Missão 04.1 — arquitetura visual e de interfaces

**Estado:** proposta para revisão do proprietário; wireframes de baixa fidelidade. Nenhuma interface definitiva ou rota nova foi implementada. O ambiente é pré-produção demonstrativa, sem pressupor lançamento comercial.

## 1. Evidência e limites

- Checkout confirmado em `/var/www/mivote_dev`, branch `mivote-3.0-django`, commit `642976c`, sem alterações antes deste documento.
- No Django local, `config/urls.py` expõe `/workspace/`, seleção de tenant, Allauth, Admin e health. `templates/base.html`, `templates/tenants/workspace.html` e `static/css/tokens.css` são a base visual provisória. A seleção de tenant é POST com CSRF e validação de associação no backend.
- O legado local (`index.html`, `assets/app.js`, `assets/style.css`, `README.md`) demonstra o conceito de enquete de escolha única, entrada por PIN/QR, lobby, controle do apresentador, telão, voto, resultados e CSV. Seu hero contém números ilustrativos; nenhum número ou logotipo deve migrar como prova real. O layout e os fluxos são referências, não a arquitetura Supabase, RPC ou `localStorage`.
- Os documentos registram 40/40 testes PostgreSQL informados pelo proprietário; esta missão não executou a suíte. Google OAuth está implementado no checkout, mas o callback real segue pendente de homologação. Preços, limites, termos, política de privacidade, clientes e métricas não estão aprovados.

## 2. Mapa de telas e sitemap proposto

`P` = público, `A` = apresentador autenticado, `V` = participante com identidade de sessão, `C` = CEO com autorização global. Rotas são **candidatas**, não URLs já disponíveis. Telas futuras devem mostrar somente funções implementadas e testadas; durante demonstrações, exemplos visuais recebem rótulo “Demonstração”.

| Área | Grupo e telas | Navegação principal | Estado / dependência |
| --- | --- | --- | --- |
| P | Landing; funcionalidades; casos de uso; SmartFlow; planos/FAQ | Navbar e âncoras, CTA cadastro, CTA participar | Conteúdo comercial condicionado ao catálogo publicado; SmartFlow explicado como futuro até entrega |
| P | Login; cadastro; confirmação/reenvio; recuperação de senha | Entrar, criar conta, voltar | Allauth já existe; desenho visual depende de mockup aprovado |
| P | Entrada por código; política de privacidade; termos de uso | Participar; rodapé | Entrada e textos jurídicos ainda precisam de implementação/aprovação |
| A | Dashboard; apresentações; criar apresentação; editor de perguntas; biblioteca de modelos | Sidebar “Visão geral”, “Apresentações”, “Modelos” | Banco/editor/modelos futuros; inicialmente escolha única |
| A | Configuração de sessão; sala ao vivo; telão; resultados; relatórios | Contexto de apresentação/sessão | Sessões, voto e histórico futuros; telão com acesso próprio |
| A | Workspace/equipe; perfil; meu plano | Seletor de tenant, menu de conta | Workspace provisório existe; equipe e plano comercial dependem de regras e backend |
| V | Entrada QR/URL ou código; identificação opcional; espera; pergunta; confirmação; resultados; encerramento | Fluxo linear, sem sidebar | Identidade pseudônima por sessão; política de nome e retenção pendente |
| C | Dashboard executivo; usuários; tenants; planos; funcionalidades por plano | Navegação global separada | Django Admin existe; painel CEO dedicado e permissões são futuros |
| C | Assinaturas; indicadores financeiros; prova social; auditoria; configurações globais | Navegação global separada | Dependem de billing, autorização de marca e trilha de auditoria |

```text
MiVote
├─ Público
│  ├─ Início ─ Funcionalidades ─ Casos de uso ─ SmartFlow ─ Planos ─ FAQ
│  ├─ Entrar ─ Criar conta ─ Confirmar e-mail ─ Recuperar senha
│  ├─ Participar por código
│  └─ Privacidade ─ Termos
├─ Apresentador [tenant ativo]
│  ├─ Dashboard
│  ├─ Apresentações ─ Nova/Editor ─ Sessões ─ Ao vivo ─ Telão
│  │                         └─ Resultados ─ Relatórios
│  ├─ Modelos
│  └─ Workspace/Equipe ─ Meu plano ─ Perfil
├─ Participante [sessão]
│  └─ Entrar ─ Identificação opcional ─ Espera ─ Pergunta
│                                  └─ Confirmação ─ Resultados ─ Fim
└─ CEO [permissão global]
   ├─ Visão executiva ─ Usuários ─ Tenants
   ├─ Planos ─ Recursos ─ Assinaturas ─ Finanças
   └─ Prova social ─ Auditoria ─ Configurações
```

## 3. Fluxos de navegação e estados

1. **Descoberta:** landing → “Começar gratuitamente” → cadastro/Google → verificação de e-mail → workspace → dashboard quando aprovado e implementado. Se a conta não for elegível, mostrar motivo e próximo passo sem criar tenant por atalho.
2. **Criação:** dashboard → apresentações → nova apresentação → editor → revisão → salvar biblioteca → criar sessão a partir de versão imutável → configurar compartilhamento. Rascunho e sessão têm estados distintos; alterar uma apresentação não altera sessão iniciada.
3. **Condução:** sessão → lobby com PIN, QR e URL textual → iniciar → pergunta aberta → revelar resultado → próxima/encerrar → resultados/relatório. SmartFlow automático entra depois dos controles e regras de concorrência homologados.
4. **Participação:** QR/URL ou PIN → validação da sessão → identificação opcional conforme política → espera → escolha → confirmação explícita → recibo de resposta → resultado, se liberado → fim. PIN inválido/expirado, queda de rede, voto repetido e sessão encerrada têm estados próprios.
5. **Tenant:** seletor no cabeçalho → POST com CSRF → checagem de associação ativa → carregar somente dados do tenant escolhido. A troca limpa contexto visual e filtros; URLs e IDs nunca autorizam acesso.
6. **CEO:** entrada global distinta → painel executivo → listas/detalhes → alteração sensível com confirmação e auditoria. Papel de proprietário de tenant não concede acesso CEO.

## 4. Arquitetura Django de apresentação proposta

```text
templates/
  base.html                         # documento, skip link, blocos, sem regra de negócio
  layouts/public.html               # navbar, rodapé e CTA públicos
  layouts/auth.html                 # sidebar, tenant ativo, breadcrumb e conta
  layouts/participant.html          # foco na pergunta; sem navegação comercial
  layouts/stage.html                # telão, alto contraste e leitura à distância
  layouts/ceo.html                  # navegação global, escopo e avisos administrativos
  components/
    navigation/                     # navbar, sidebar, breadcrumbs, tabs, tenant switcher
    feedback/                       # alert, form errors, toast, empty/loading/error
    forms/                          # field, choice, validation summary, actions
    data/                           # table, filter, pagination, stat, chart + table
    session/                        # pin, qr + URL, status, question, results
    overlays/                       # dialog, confirmation
  public/ accounts/ presenter/ participation/ ceo/
static/css/
  tokens.css                         # única fonte de tokens
  base.css components.css layouts.css pages/*.css
static/js/                            # apenas aprimoramentos progressivos por módulo
```

Views recebem dados já escopados por tenant e papel; templates apenas apresentam. Serviços de domínio controlam ações, limites e estados. Usar URLs nomeadas, formulário POST com CSRF, autoescape, mensagens acessíveis e autorização no backend. Fragmentos de template não substituem checagem de permissão. Allauth deve ser estilizado sem alterar garantias de confirmação e vinculação Google. Catálogo publicado alimenta planos; páginas jurídicas precisam de conteúdo aprovado antes de publicação. Não depender de Supabase ou estado de voto em navegador; PostgreSQL governa sessões/votos e Redis serve à comunicação.

## 5. Inventário do Design System

| Camada | Componentes e estados mínimos |
| --- | --- |
| Fundação | Cores institucional/lavanda/neutros e pares semânticos; escala 8 px; grid 12/8/4; tipografia; bordas, raio, foco e movimento reduzido |
| Navegação | Navbar, sidebar recolhível, seletor de tenant, menu de conta, breadcrumb, tabs, paginação; ativo/expandido/teclado/mobile |
| Ações | Botões primário, secundário, textual e perigoso; links; loading, disabled, confirmação e prevenção de clique repetido |
| Entrada | Input, textarea, select, radio, checkbox, switch, busca, filtro, campo PIN, alternativa de voto; rótulo, ajuda, erro, obrigatório e sucesso |
| Conteúdo | Seção, card apenas quando agrupa, badge de estado, tabela, métrica com período/fonte, gráfico com valores e tabela alternativa, FAQ |
| Sessão | PIN copiável, QR com URL textual, progresso, cronômetro futuro, status de conexão, pergunta, confirmação e painel de resultados |
| Feedback | Banner, toast com anúncio moderado, resumo de erros, estado vazio com próxima ação, skeleton/loader, erro de rede e recuperação |
| Sobreposição | Dialog e menu com foco contido/retornado, Esc, título e ação destrutiva confirmada |

Tokens atuais em `static/css/tokens.css` são ponto de partida. Expandir `--space-*`, superfícies, estados, tipografia e larguras somente após mockups e teste de contraste. Preferir superfície branca, bordas e espaços; lavanda para orientação e roxo para ações. O logo local requer validação de uso e variantes legíveis. Ícones em grade 20/24 px, com rótulo acessível. Bento grid somente para destacar grupos de funções, sem cards vazios ou repetidos.

## 6. Hierarquia da landing e do dashboard

**Landing, do topo ao rodapé:** navbar compacta (marca, produto, casos, planos, entrar, participar) → hero de duas colunas com título, benefício, CTA Free e prévia rotulada “Demonstração” → faixa de prova social *somente se houver autorização vigente* → três passos criar/compartilhar/apresentar → bento de recursos efetivamente disponíveis ou claramente marcados como previstos → casos educação/empresas/eventos/instituições sem alegar clientes → SmartFlow com estado de disponibilidade explícito → planos do backend, preço/limite apenas quando aprovados e publicados → FAQ factual → CTA final → rodapé jurídico. Sem prova social aprovada, a faixa é omitida, sem espaço reservado.

**Dashboard:** cabeçalho com tenant ativo e ação “Nova apresentação” → resumo operacional com período e fonte → lista de apresentações/sessões recentes com status e ação contextual → próxima ação e estados vazios → atalhos para resultados/relatórios quando existirem. Métricas não são exibidas sem origem confiável. Sidebar organiza visão geral, apresentações, modelos, resultados, equipe, plano e conta; itens não entregues não aparecem como executáveis. O seletor de tenant é visível quando houver múltiplas associações válidas.

## 7. Wireframes esquemáticos, baixa fidelidade

```text
LANDING DESKTOP · 12 colunas
┌ Marca ─── Produto ─ Casos ─ Planos ───── Participar ─ Entrar ─ Começar ┐
│ Título + benefício (6 col)      │ Prévia de enquete (6 col)             │
│ Texto curto · CTA Free          │ [DEMONSTRAÇÃO] pergunta/resultados     │
├ [prova social autorizada; seção omitida se ausente] ──────────────────┤
│ 01 Crie             │ 02 Compartilhe      │ 03 Apresente              │
│ Recurso maior 6 col │ Recurso 3 col       │ Recurso 3 col             │
│ Casos de uso        │ SmartFlow           │ Planos publicados        │
│ FAQ ─────────────────────── CTA final ────────────────────────────────│
└ Rodapé institucional · Privacidade · Termos ─────────────────────────┘

DASHBOARD DESKTOP
┌ Sidebar 2 col ┐┌ Tenant ativo ─ Busca/conta ───────────────────────────┐
│ Visão geral   ││ Título · período/fonte         [Nova apresentação]   │
│ Apresentações │├ Resumo/ações úteis ──────────────────────────────────┤
│ Modelos       ││ Apresentações recentes [status] [continuar]          │
│ Resultados    ││ Sessões recentes      [status] [abrir resultado]    │
│ Workspace    ││ Estado vazio / próximo passo                          │
└───────────────┘└───────────────────────────────────────────────────────┘

PARTICIPANTE MOBILE · 4 colunas
┌ MiVote ─ Sessão / progresso ┐
│ Pergunta 2 de 5             │
│ Enunciado legível           │
│ ○ Resposta A                │
│ ○ Resposta B                │
│ ○ Resposta C                │
│ [Confirmar resposta]        │
│ Estado de conexão/ajuda     │
└─────────────────────────────┘

APRESENTADOR AO VIVO / TELÃO
┌ Sessão · status ───── PIN + QR + URL ┐
│ Pergunta atual / progresso          │
│ Participação e resultado autorizado │
│ [Abrir] [Revelar] [Próxima] [Fim]   │  controles só na área do apresentador
└─────────────────────────────────────┘

CEO DESKTOP
┌ Navegação global ┐┌ Escopo global · período · fonte ───────────────────┐
│ Visão executiva  ││ Indicadores aprovados / estado dos dados           │
│ Usuários/Tenants ││ Tabela filtrável → detalhe → ação auditada          │
│ Planos/Recursos  ││ Avisos operacionais e pendências                   │
│ Auditoria        │└────────────────────────────────────────────────────┘
└───────────────────┘
```

## 8. Responsividade e acessibilidade

- Desktop ≥1024 px: 12 colunas, conteúdo máximo aproximado 1200–1280 px, gutter 24 px. Tablet 640–1023 px: 8 colunas, gutter 16 px, sidebar recolhida. Mobile ≤639 px: 4 colunas, gutter 16 px, navegação em menu acessível; ordem por importância e uma ação primária por bloco.
- Hero passa de duas colunas a pilha, com CTA antes da prévia. Bento vira lista de seções. Dashboard prioriza ação, estado e lista; tabelas mostram colunas essenciais, detalhe sob demanda e rolagem horizontal rotulada quando necessária.
- Participação usa controles preferencialmente 44×44 px, PIN com teclado numérico e alternativa textual ao QR. Telão amplia texto e contraste sem colocar controles sensíveis na projeção. Reflow a 320 CSS px, zoom 200%, orientação variável, foco visível e não encoberto.
- Alvo WCAG 2.2 AA: texto normal ≥4,5:1, grande/UI ≥3:1; teclado completo, skip link, rótulos persistentes, erros associados, mensagens ao vivo moderadas, redução de movimento. Gráficos têm números, legenda e tabela. Testar estados de rede lenta, vazio, erro, permissão negada e sessão expirada.

## 9. Sequência de implementação após aprovações

1. Validar esta arquitetura, conteúdo e prioridade demonstrativa. Produzir mockups de alta fidelidade de landing, dashboard, editor, sala, participante, telão e CEO em desktop/mobile; registrar versão e aprovação.
2. Fundação visual: tokens validados, layouts, componentes e estilização Allauth/workspace, sem alterar autenticação. Testes de acessibilidade e regressão dos fluxos atuais.
3. Landing factual, conteúdo jurídico aprovado e catálogo publicado; remover/ocultar módulos não entregues. Cadastro/entrada pública só com proteção contra abuso e homologação operacional.
4. Apresentações e editor de escolha única; modelos versionados e permissões por tenant. Depois sessões persistidas, PIN/QR, lobby, controle e participação com votos transacionais.
5. Resultados, histórico, telão e CSV; em seguida tempo real e SmartFlow com reconexão, idempotência e política de elegíveis.
6. Tipos extras/relatórios; planos/limites/assinaturas/CEO e prova social quando decisões comerciais, jurídicas e autorizações estiverem registradas.

Cada módulo exige testes pertinentes de isolamento entre tenants, IDOR, CSRF, permissões, concorrência quando aplicável, regressão dos testes existentes e revisão visual. A demonstração funcional pode evoluir no DEV sem pressupor implantação da Missão 03 em produção.

## 10. Critérios de aceite e decisões pendentes

- **Arquitetura visual:** todos os caminhos têm entrada, retorno e estados de erro; ações de apresentador, participante e CEO são distinguíveis; telas e termos estão aprovados pelo proprietário.
- **Mockups:** telas principais em desktop/mobile e adaptação tablet; primeira dobra, densidade, contraste, foco, estados vazio/erro/loading e conteúdo demonstrativo identificados. Aprovação registrada antes de interface definitiva.
- **Funcional:** navegação por teclado e 320 px; HTML sem dependência de JS para ações essenciais quando viável; URLs nomeadas; CSRF; autorização no backend; dados privados escopados; não anunciar recursos indisponíveis. Testes PostgreSQL somente com autorização expressa no ambiente dedicado.
- **Decisões pendentes:** texto jurídico e retenção, identificação opcional do participante, disponibilidade/ordem do SmartFlow, preços/limites finais, autorização institucional de marca, métricas e escopo inicial do CEO. O proprietário deve aprovar esses itens antes de sua publicação ou implementação dependente.

**Risco principal:** o documento organiza recursos futuros; isso não equivale a disponibilidade. A UI demonstrativa deve indicar claramente o que funciona, e o corte comercial depende de homologação, infraestrutura recuperada e aprovação própria.
