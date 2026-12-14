# Design system MiVote 3.0

**Estado:** padrão visual do protótipo aprovado pelo proprietário para landing, dashboard e editor em 2026-12-07. A Missão 04.3 estendeu esse padrão às demais telas do protótipo; as interfaces Django posteriores foram integradas e seguem em evolução. Identidade institucional oficial: MiVote · Meu Voto Inteligente.

## Padrão efetivamente materializado no protótipo

- Referências visuais obrigatórias: `prototype/index.html` para comunicação pública; `prototype/dashboard.html` para o shell autenticado; `prototype/editor.html` para telas contextuais de maior complexidade. Preservar a composição aprovada ao evoluir os componentes.
- Navegação autenticada: logotipo original, workspace visível, grupos de trabalho e preferências, item ativo discreto, plano ao pé da sidebar, breadcrumb, atalho de participação e menu de usuário. A entrada CEO é separada; autorização futura exige backend.
- Composição: grid de 12 colunas no desktop, blocos compactos, fundo branco ou neutro, lavanda pontual, bordas leves, sombra mínima. Indicadores, atalhos, tabelas e painéis devem ter função clara. O editor usa lista lateral, área de edição e prévia sincronizada.
- Componentes reutilizados em `prototype/assets/css/`: tokens em `design-system.css`; controles, navegação, modal, feedback e tabelas em `components.css`; composição das telas em `pages.css`, `editor.css` e `extended.css`. Consolidar no Django por componentes de template e CSS compartilhado ao integrar, sem copiar folhas inteiras sem revisão.
- Ícones do shell do apresentador são SVG embutidos com a mesma grade e traço. A tela do participante não usa sidebar; o telão dedicado não mostra controles administrativos. Gráficos mantêm valores textuais e tabela alternativa.
- Todo número, PIN, nome de workspace, resultado, CTA de plano e SmartFlow do protótipo é demonstrativo. Não há sincronização real, checkout, backend de enquetes ou autorização CEO nessa camada estática. Preços e limites seguem sem aprovação.

**Verificação pendente:** conferir visualmente, em navegador local, as larguras 1366, 1440, 1920, 768, 360, 390 e 430 px, inclusive altura útil, rolagem, teclado, foco e contraste. A sandbox desta missão não permitiu validação headless; os critérios WCAG 2.2 AA continuam meta a testar antes da integração definitiva.

**Checkpoint visual 04.4:** a fase de prototipação foi encerrada por decisão do proprietário. As nove interfaces demonstrativas de `prototype/` são landing, dashboard, editor, apresentação ao vivo, participante, resultados, planos, CEO e telão. A landing desktop e o padrão visual do editor receberam validação expressa; as demais telas seguem como aplicação coerente desse padrão e requerem revisão responsiva e interativa em navegador antes de integração definitiva. O protótipo não é a implementação funcional Django.

## Princípios

Interface Premium Enterprise SaaS: estrutura previsível, densidade útil, baixo ruído, ações evidentes e leitura rápida. A hierarquia visual deve partir da tarefa, com modulação em cards apenas onde agrupar conteúdo ajuda. Nunca publicar marcas, métricas ou depoimentos sem evidência e autorização.

### Variante visual do Quiz

O Quiz usa uma camada visual contextual em `static/css/quiz.css`: shell administrativo claro, telão roxo profundo (`--quiz-night`, `--quiz-plum`) e destaque dourado (`--quiz-gold`) para cronômetro, pódio, campeão e pontuação. O editor compartilha estrutura e ações com a Enquete; a variante altera cards de perguntas, alternativa correta e prévia, sem alterar persistência ou permissões. Telão, participante, controle e relatórios seguem a mesma linguagem. Número, posição, texto e ícone acompanham as cores para que resultados não dependam apenas de cor. Estados de foco e movimento reduzido permanecem obrigatórios. A camada visual não determina prazos, respostas corretas ou transições; esses dados vêm exclusivamente do servidor.

## Tokens propostos

Tokens devem ficar centralizados em CSS e versões dos mockups. Validar contraste antes de fixar valores.

| Grupo | Tokens iniciais |
| --- | --- |
| Cor | `brand-700 #5622BD`, `brand-600 #6934C7`, `lavender-50 #F8F5FD`, `lavender-100 #F0E9FA`, `ink-900 #201B2B`, `ink-600 #5B5566`, `border #DED9E7`, `surface #FFFFFF` |
| Semântica | sucesso, alerta, erro e informação com pares fundo/texto e estado de foco definidos após teste de contraste. Cor nunca é o único indicador. |
| Espaçamento | escala 8 px: 4, 8, 16, 24, 32, 40, 48, 64, 80; 4 px apenas para microajustes. |
| Raio | 8 px em controles, 12 px em cards densos, 16 px em painéis e 24 px em destaque. |
| Sombra | uma elevação leve para menus e painéis flutuantes; separação principal por borda e espaço. |
| Tipo | família sans profissional com fallback de sistema; corpo 16 px, secundário 14 px, títulos 24–48 px conforme contexto; altura de linha 1,4–1,6. |

Definir tokens para estados hover, foco, disabled, selected, loading e feedback. Ícones consistentes em grade de 20/24 px, sempre com nome acessível quando acionáveis. Evitar neon, gradientes fortes, glassmorphism, inclinações e sombras pesadas.

## Grid e composição

- Desktop: 12 colunas; notebook usa a mesma estrutura com conteúdo de largura máxima aproximada de 1200–1280 px e margens proporcionais.
- Tablet: 8 colunas. Mobile: 4 colunas. Gutter em múltiplos de 8 px, típico 24 px desktop, 16 px tablet e mobile.
- Breakpoints de referência: até 639 px mobile, 640–1023 px tablet, 1024 px ou mais desktop; ajustar por conteúdo, não apenas dispositivo.
- Primeira dobra da landing deve comunicar proposta, CTA primário e demonstração realista sem comprimir a leitura. Sidebar pode recolher; controles essenciais permanecem visíveis.
- Cards usam título, conteúdo e ação alinhados; bento grid somente quando melhorar escaneabilidade. Tabelas priorizam colunas essenciais e podem rolar horizontalmente com cabeçalhos legíveis.

## Páginas e padrões

**Landing:** cabeçalho compacto; hero de duas colunas com demonstração contextualizada; prova social apenas com marcas autorizadas; três etapas de uso; recursos; aplicações em educação, empresas, eventos e treinamentos; planos carregados do backend; CTA final; rodapé compacto. Sem estatísticas inventadas. Exemplos visuais devem dizer “demonstração”.

**Produto:** sidebar por contexto (enquetes, sessões, análises, equipe, conta; administração CEO separada); cabeçalho compacto; indicadores de período e origem claros; filtros próximos da tabela ou gráfico; formulários em seções; estados vazios com próxima ação; confirmação em operações sensíveis; feedback de salvamento e erro. Telão privilegia legibilidade a distância; participação mobile privilegia toque e progresso.

**Componentes:** botão primário/secundário/terciário/perigoso; link; campo, select, checkbox, radio, switch; grupo de alternativas; card; badge; tabela; filtro; paginação; gráfico; modal; toast; banner; navegação; breadcrumbs; tabs; spinner/skeleton; estado vazio; QR e PIN. Cada componente deve especificar estados, comportamento teclado, texto de erro, responsividade e variações claro/escuro quando necessárias ao telão.

## Acessibilidade e responsividade

- WCAG 2.2 AA como referência. Verificar contraste 4,5:1 em texto normal e 3:1 em texto grande e elementos de interface; foco visível e não encoberto.
- Navegação integral por teclado, ordem lógica, skip link, rótulos persistentes, mensagens de erro associadas ao campo e anúncios moderados para atualização ao vivo.
- Áreas de toque de pelo menos 24×24 CSS px segundo WCAG 2.2, preferindo 44×44 px nos fluxos mobile. Não depender de gesto complexo ou cor isolada.
- Suportar zoom de 200%, reflow a 320 CSS px, redução de movimento, orientação variável e redes lentas. Resultados em tempo real não devem roubar foco.
- Gráficos devem ter legenda, valores textuais e alternativa tabular; PIN e QR sempre acompanhados de URL ou entrada textual.

## Critérios de aprovação visual

**Landing da Missão 16 (checkout DEV):** `static/css/landing.css` aplica o shell público existente com grid de 12 colunas, hero compacto, amostra ilustrativa de telão/celular/ranking, bento de recursos, Try MiVote e cards de planos do catálogo. Roxo profundo identifica a experiência Quiz, dourado destaca progresso e pontuação, lavanda separa seções. A interface não foi homologada visualmente em navegador real; preservar o escopo das regras CSS ao integrar outras páginas.

Apresentar mockups de alta fidelidade para landing, dashboard do apresentador, editor, sala, participante mobile, telão e administração CEO, em desktop e mobile, antes da implementação definitiva. Validar com o proprietário: identidade, primeira dobra, clareza das ações, densidade, dados reais versus demonstração, contraste, foco, estados vazios/erro e adaptação em tablet. Registrar comentários e versão aprovada.
