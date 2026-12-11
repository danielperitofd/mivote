# Missão 07 — SmartFlow e comunicação em tempo real

## Estado e protocolo

PostgreSQL continua sendo a fonte de sessões, elegibilidade e votos. `config/asgi.py` roteia HTTP e WebSocket; `AllowedHostsOriginValidator` verifica a origem e `AuthMiddlewareStack` recupera a sessão Django. O participante usa `/ws/participant/<uuid>/`; apresentador e telão usam `/ws/live/<uuid>/presenter/` e `/ws/live/<uuid>/stage/`. Cada caminho revalida autorização no início e a cada heartbeat/evento. PIN não autoriza controle. Grupos Channels têm o UUID interno e audiência no nome; eventos estruturais levam tipo e revisão. Presença, ingresso e contagem de respostas são notificações transitórias sem revisão e não forçam reload. A carga inicial contém estado e revisão, e o navegador recupera a representação HTTP autorizada. Operações de escrita continuam em POST com CSRF. Eventos são enviados em `transaction.on_commit`; falha no transporte não reverte a transação e a próxima consulta HTTP recompõe o estado.

O navegador envia heartbeat a cada 15 segundos e reconecta com backoff exponencial e jitter. Sem WebSocket saudável, consulta HTTP a cada 5 segundos; conectado, ressincroniza a cada 60 segundos. Apenas uma rotina de consulta fica ativa. Clientes ignoram revisões antigas. Handshakes têm limite amplo por peer ASGI e limite restrito por identidade autorizada; o peer pode ser o proxy. Não se confia em cabeçalhos de IP encaminhados. Com cache local, o limite é por processo; nos ambientes Beta/Demo o cache dedicado Redis é compartilhado.

## Presença e elegibilidade

Cada conexão de participante tem TTL de 35 segundos em Redis ou no backend de memória do teste. Múltiplas abas da mesma identidade contam como um participante conectado. Inscritos são registros persistentes; conectados são presença temporária. Ao abrir pergunta, o serviço congela os inscritos presentes em `EligibleParticipant`, com unicidade por participante e pergunta. Entradas tardias aguardam a próxima pergunta. Desconexão não remove elegibilidade. Nenhum elegível impede avanço automático; o apresentador pode intervir manualmente. Falha no serviço de presença impede abertura de pergunta, preservando a sessão e os votos confirmados.

## Avanço

Modos: manual ou SmartFlow quando todos os elegíveis responderem. O prazo opcional é configurado separadamente em ambos: no manual, encerra respostas sem avançar; no SmartFlow, conclui a pergunta e aplica a política de resultados e avanço. O valor legado `timer` permanece aceito para sessões já configuradas. Voto bloqueia a sessão com `select_for_update`, valida estado, deadline, elegibilidade e alternativa, e usa a restrição única de resposta. Após o último voto elegível, a mesma transação encerra a pergunta e, conforme configuração, publica resultados, abre a próxima ou finaliza. Publicação automática de resultados mantém uma janela persistida de cinco segundos antes da próxima transição SmartFlow. Intervenções manuais usam o mesmo lock e validação de estado; transição repetida falha sem duplicar avanço. O prazo é comparado no servidor e processado pelo comando idempotente `process_live_deadlines`, seguro para execuções repetidas e múltiplos processos. Uma pergunta sem elegíveis não avança quando vence o prazo.

**Dependência operacional:** o temporizador e a saída automática da tela de resultados exigem execução periódica externa do comando. Nenhum worker ou serviço Linux foi instalado nesta missão. Sem executor, o voto não é aceito após o prazo, mas a transição pode permanecer pendente até intervenção manual ou execução do comando. O relógio do navegador é apenas informativo.

## Configuração

No dashboard, abra **Apresentações → Editor → Criar sessão e configurar**. A criação leva ao **lobby**, cuja configuração aparece antes da prévia e do botão **Iniciar apresentação**. Escolha condução, limite, publicação de resultados e encerramento; clique **Salvar configuração** antes de iniciar. A central exibe o modo persistido. Configurações só podem ser alteradas no lobby. O encerramento automático após a última pergunta aplica-se às transições SmartFlow; no modo manual, o apresentador finaliza usando o controle. A publicação automática após encerramento manual da pergunta é aplicada imediatamente. O prazo e a saída automática da tela de resultados exigem executor externo.

No DEV, `MIVOTE_DEV_REDIS_URL` habilita `channels_redis` com prefixo `mivote:dev:channels`; a presença usa namespace `mivote:dev:presence`. Sem essa variável, o backend em memória permite somente um processo e não demonstra sincronização entre workers. TEST usa `InMemoryChannelLayer` e presença em memória isolada; produção usa `REDIS_URL` e prefixos próprios. Bancos lógicos Redis não são fronteiras de segurança. Não usar FLUSHDB/FLUSHALL. Configurar URL Redis exclusiva e política de acesso antes de homologação integrada. O comando de processamento de prazos usa as mesmas variáveis Django do servidor; sua periodicidade operacional deverá ser definida após homologação.

## Homologação DEV, após autorização do proprietário

1. Confirmar banco e credenciais DEV conforme `DEVELOPMENT_05_1.md`; não usar banco de produção.
2. Aplicar `apps/live_sessions/migrations/0002_eligibleparticipant_and_more.py` no banco DEV autorizado com `DJANGO_SETTINGS_MODULE=config.settings.development .venv/bin/python manage.py migrate`.
3. Configurar URL Redis exclusiva em `MIVOTE_DEV_REDIS_URL` se houver homologação multi-worker autorizada. Para iniciar com chave persistente e arquivos estáticos, usar `./scripts/setup-dev.sh` uma vez e depois `./scripts/start-dev.sh`, conforme `DEVELOPMENT_05_1.md`. O servidor ASGI usa `runserver --noreload` em `127.0.0.1:8095`; não iniciar outra instância na mesma porta.
4. Abrir sessão no apresentador, escolher modo, conectar participantes em navegadores distintos, verificar inscritos/conectados/elegíveis e votar. Testar recarga, duas abas, entrada tardia e perda de conexão.
5. Para prazo, executar manualmente `DJANGO_SETTINGS_MODULE=config.settings.development .venv/bin/python manage.py process_live_deadlines` após vencimento. Automatização posterior requer executor externo controlado.

## Limites e riscos

- Integração real Redis e concorrência PostgreSQL entre processos ainda requerem testes autorizados no ambiente dedicado. A suíte SQLite testa regras sem reproduzir locking PostgreSQL.
- Presença em memória não serve para múltiplos processos; a presença Redis é efêmera e não prova identidade física. O voto único continua por identidade de navegador.
- O handshake WebSocket completo não foi validado em navegador nesta sandbox; autorização, protocolo de grupos e testes HTTP foram verificados localmente. Revalidar Origin, renovação/revogação da sessão e reconexão durante homologação DEV.
- A publicação pós-commit pode falhar; fallback e ressincronização HTTP recuperam o estado, sem garantia de entrega individual de todos os eventos.
- Limites por IP com cache local são por processo. Antes de exposição pública, aplicar limite compartilhado e revisar capacidade, observabilidade e retenção.

## Consolidação 07.3 — presença HTTP e recuperação explícita

O ingresso HTTP registra presença imediatamente. Consultas autenticadas de status do participante renovam a presença com TTL de 90 segundos, inclusive quando a aba fica oculta; conexões WebSocket usam TTL de 35 segundos. Ambas usam a mesma identidade de participante e a contagem deduplica as conexões. Navegadores podem reduzir a frequência de tarefas em segundo plano, portanto a presença continua sendo uma estimativa temporária. O cliente mostra separadamente tempo real, reconexão, HTTP funcional e ausência de conexão.

Uma pergunta aberta com zero elegíveis não avança automaticamente. Após os inscritos abrirem a sala, o apresentador pode usar **Incluir presentes nesta pergunta**. A operação só aceita uma pergunta sem elegíveis e sem respostas, bloqueia a sessão, congela o novo conjunto e rejeita repetição. Caso já haja elegíveis ou votos, o conjunto permanece imutável. Participantes ingressados depois da abertura aguardam a próxima pergunta, salvo essa recuperação explícita e segura.

O teste de autorização por sessão HTTP e a regra de origem são automatizados. O handshake ASGI completo no ambiente de teste SQLite não concluiu nesta sandbox; não há evidência suficiente para atribuir a falha WebSocket observada no navegador a uma única causa. A Beta privada exige verificar o handshake em navegador e logs DEV sem divulgar cookies ou credenciais.

## Requisitos mínimos antes de uma Beta privada

- Origem HTTPS própria, `ALLOWED_HOSTS` e validação de Origin alinhados à origem pública; WebSocket via `wss://` com encaminhamento de Upgrade pelo proxy. Testar cookies de sessão no handshake, reconexão e revogação. Não publicar DEV por loopback.
- Redis Channel Layer e presença compartilhada configurados em instância/namespace dedicados; validar perda e retorno do Redis, sem FLUSHDB/FLUSHALL. Presença em memória atende apenas a um processo.
- Executor periódico durável para `process_live_deadlines`, com monitoramento, antes de anunciar prazo e publicação automática de resultados como plenamente operacionais.
- `MIVOTE_PARTICIPATION_BASE_URL` com origem HTTPS externa validada para gerar QR e link alcançáveis por celulares.
- Testes autorizados de concorrência PostgreSQL e integração Redis em ambientes isolados; verificar voto único, avanço idempotente, isolamento entre tenants, CSRF, rate limiting compartilhado, retenção e observabilidade sem dados pessoais.
