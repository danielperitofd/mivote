# Missão 19.3 — MiVote Analytics

**Estado:** implementação local no checkout WORK. Integração externa, publicação e homologação visual não realizadas. O motor de votação e o motor financeiro não foram alterados.

## Dados e cálculos

O dashboard lê somente sessões **finalizadas**, a apresentação e os snapshots de perguntas e alternativas da própria sessão. Não recalcula respostas a partir da apresentação editável. Inscritos são registros de `Participant`, inclusive os que não votaram. Elegíveis são os conjuntos congelados em `EligibleParticipant` quando cada pergunta foi aberta; desconexão posterior não altera o denominador. A taxa geral é a contagem de **pessoas elegíveis distintas que responderam ao menos uma pergunta** dividida pela contagem de pessoas elegíveis distintas. A taxa por pergunta usa elegíveis daquela pergunta. A distribuição de alternativas usa todas as respostas persistidas da pergunta como denominador. Sem denominador, a interface mostra “—” ou “sem denominador”, nunca 0% presumido.

No Quiz, o percentual de acertos usa a alternativa correta do snapshot e apenas quem respondeu à pergunta. Dificuldade lista, entre as perguntas com respostas, as menores taxas de acerto abaixo de 100%. O ranking reutiliza `live_sessions.services.ranking`, com pontuação e critério de desempate existentes. Não há ranking na Enquete. Um apelido é autoidentificação opcional e não comprova identidade civil. Ranking e desempenho individual são omitidos do Analytics se qualquer inscrito estiver sem apelido; não se inventam nomes.

## Acesso e direitos

`advanced_reports` controla o dashboard; `pdf_excel_export` controla as exportações, além de exigir o primeiro direito. Ambos precisam estar habilitados para o tenant e marcados tecnicamente como implementados. A migration reversível `billing.0007` marca esses dois recursos como implementados; `init_plans` os cria como implementados somente se ainda não existirem. Direitos existentes de Pro e Premium e concessões individuais permanecem configuráveis; Free mantém resultados básicos, sem acesso automático ao Analytics. O limite `history_days` do plano ou concessão também é aplicado ao dashboard e aos downloads.

As rotas exigem conta autenticada com papel de proprietário, administrador ou apresentador ativo no tenant. Cada busca por apresentação e sessão é limitada ao tenant no backend. IDs de outro workspace retornam 404. Sessões ainda em andamento e canceladas não geram relatório avançado. A interface não cria nenhum endpoint de pagamento.

## PDF e XLSX

PDF local por `reportlab==4.2.5`: logo PNG versionado no checkout, resumo, gráficos de barras com valores textuais, distribuição, dificuldade e ranking quando permitido. Tabelas longas repetem cabeçalhos e fluem entre páginas; todas têm paginação no rodapé. Não há acesso a imagens, fontes ou serviços externos. A saída XLSX usa `openpyxl==3.1.5` em modo `write_only`, com abas Resumo, Perguntas e Distribuição. A aba Desempenho individual só existe para Quiz cuja sessão tem apelido informado para **todos** os inscritos. Textos que podem iniciar fórmulas recebem prefixo literal antes de entrar na planilha; caracteres XML inválidos são removidos. O arquivo não contém e-mails, tokens de sessão ou hashes de identidade.

Para limitar custo síncrono, o relatório recusa sessões acima de 100 perguntas, 800 alternativas, 500 inscritos, 35.000 elegibilidades ou 35.000 respostas, e arquivos acima de 8 MiB. O backend devolve 413 e não envia arquivo parcial. Cada usuário pode iniciar até seis downloads por minuto por tenant; cache indisponível bloqueia o download. As listas dos filtros exibem até 200 apresentações e 100 sessões recentes. Sessões maiores exigem desenho de processamento assíncrono antes da publicação.

## Validação e limites

Testes locais em `config.settings.test` e SQLite em memória verificam denominadores, acertos, distribuição, dificuldade, ranking e anonimato, PDF/XLSX válidos, proteção contra fórmulas, Free/Pro/concessões, papel, janela de histórico, IDOR e limite de volume. O PDF ainda exige revisão visual real para quebras de página, tipografia e contraste; a tela exige verificação em desktop, tablet e celular. PostgreSQL concorrente, carga máxima, acessibilidade WCAG e tempo de geração precisam de homologação em ambiente isolado. Nenhum banco persistente foi acessado nesta missão.

**Resultado local:** 285 testes Django executados, 273 aprovados, 12 ignorados e zero falhas. O teste JavaScript existente, `makemigrations --check --dry-run`, `pip check` e `git diff --check` passaram. As dependências novas foram instaladas apenas em `.venv-work` nas versões fixadas em `requirements.txt`. O fluxo de Preview atual bloqueia mudanças em `requirements.txt`; implantação futura exige revisão e autorização específicas para dependências e migration, sem contornar esse bloqueio.
