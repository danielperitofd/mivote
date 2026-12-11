# MiVote Quiz — Missão 09

## Implementação

`Presentation.kind` aceita `opinion` e `quiz`; apresentações anteriores continuam `opinion`. O editor marca uma única alternativa correta por pergunta, com restrição parcial única no banco. Para tornar um Quiz pronto, todas as perguntas precisam de duas a seis alternativas e exatamente uma correta. A sessão copia modalidade, enunciados, alternativas e correção; mudanças posteriores na apresentação não alteram o histórico.

Ao criar a sessão de Quiz, os padrões são lobby 60 s, pergunta 20 s, pódio 5 s, SmartFlow com prazo, publicação e finalização automáticas. O apresentador pode ajustar os três tempos antes de liberar o lobby. O POST `release` persiste o prazo do lobby. O executor `process_live_deadlines` inicia a primeira pergunta ao vencer o lobby se houver inscritos com presença válida; sem eles, deixa a sessão no lobby aguardando nova liberação ou início manual. O conjunto elegível é congelado por pergunta. **Mesmo após o último voto elegível, a pergunta do Quiz permanece aberta até o prazo integral configurado**; só o deadline ou uma ação manual do apresentador a encerra. Quiz passa por `correction` (1 s), `podium` (tempo configurado), próxima pergunta e `finished` após a última. Pausa e retomada deslocam os prazos persistidos; os POSTs manuais permitem encerrar, avançar e finalizar. Enquetes de opinião mantêm avanço por último voto elegível.

Cada voto recebe 1.000 pontos se correto e zero caso contrário. O servidor calcula `elapsed_ms` desde `SessionQuestion.opened_at`; resposta tardia é rejeitada sob lock da sessão. Ranking ordena pontos decrescentes e tempo médio de acertos crescente. Pontos e média iguais recebem a mesma posição; a ordenação de exibição restante usa horário de ingresso e UUID. O pódio lista até três acertos mais rápidos e preserva posição empatada quando o tempo registrado coincide. A porcentagem individual usa acertos sobre o total de perguntas do Quiz.

Antes da correção, HTML do participante e do telão, status JSON e eventos WebSocket não incluem marcação de alternativa correta. Após a correção, o público vê a resposta e os agregados da pergunta. O relatório detalhado por sessão finalizada e o consolidado de sessões da apresentação são acessíveis somente ao apresentador autorizado. Votos são únicos por participante e pergunta, com CSRF, identidade anônima de sessão e autorização por tenant no backend.

## Diagnóstico P0

O código no checkpoint `8dd8563` já persistia o voto antes do avanço SmartFlow. Quando a última resposta elegível entra, a sessão abre a pergunta seguinte na mesma transação. O indicador `answered` passa a contar a **nova** pergunta e pode mostrar zero; `response_total` permanece acumulado. A central agora explicita a pergunta anterior e o total. O teste HTTP integrado confirma o POST, a linha `Response` e a contagem acumulada. Isto explica um cenário reproduzível; o relato online de zero votos não foi verificado diretamente contra banco ou navegador remoto.

## Executor e precisão

`process_live_deadlines` lê deadlines persistidos e aplica cada transição sob `select_for_update`; nova execução é idempotente. O modelo de timer versionado em `deploy/demo/` usa `OnUnitInactiveSec=1s` e `AccuracySec=100ms`. Como o serviço é `Type=oneshot` e a nova ativação é contada após sua inatividade, o mesmo unit não executa em paralelo; o intervalo real inclui também a inicialização do Django, a consulta ao banco e eventuais atrasos do host. Isso **não** garante precisão de 100 ms. O deadline de voto é verificado no próprio POST, então atraso do executor não estende a janela de votação. Os status HTTP fornecem deadline e horário atual do servidor ao cronômetro; em zero, a interface indica processamento e desabilita o formulário, sem substituir a validação do backend. Monitorar duração e falhas do executor em ambiente confiável. Nenhum timer ou serviço ativo foi alterado. Sem executor ativo, o Quiz **não** avança por prazo; controles manuais continuam disponíveis.

## Migrações e atualização segura

Novas migrações: `presentations.0002`, `live_sessions.0003`, `live_sessions.0004` e `live_sessions.0005`. A 0003 substitui a restrição de PIN ativo para incluir correção/pódio e adiciona campos de prazo, pontuação e snapshot. A 0004 adiciona a modalidade congelada da sessão; sessões anteriores recebem `opinion`. A 0005 registra a espera após lobby sem presentes. Nenhuma migração publicada foi editada.

Antes de atualizar qualquer instalação, obter backup verificável do banco, testar restauração em ambiente isolado e planejar janela de manutenção. Atualizar código e dependências no ambiente separado, conferir `check` e `makemigrations --check`, aplicar migrações com settings explicitamente escolhidas pelo operador e executar `collectstatic`. Reiniciar somente processos da instalação alvo após aprovação operacional. Verificar apresentação antiga como enquete, Quiz novo, três clientes independentes, executor, relatório e isolamento. Para rollback de código, preferir restauração do backup anterior às migrações, pois votos e Quiz criados após o backup não existem na versão antiga. Não reverter migrações com dados reais sem plano de reconciliação.

## Limitações de homologação

O teste SQLite local executou dez perguntas e três clientes HTTP independentes, voto, correção, pódio, ranking, pausa, prazo e isolamento básico. O simulador JavaScript verifica estabilidade de conexão, fallback e reconexão, mas não equivale a WSS real. Não houve acesso ao PostgreSQL persistente, Redis compartilhado, navegador real, iPhone, Cloudflare ou instalação DEMO. O fluxo online permanece **não homologado** nesta missão.
