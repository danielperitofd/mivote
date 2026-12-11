# Missão 06 — sessões interativas persistidas

## Domínio e decisões

- `LiveSession` pertence a tenant, apresentação e apresentador. PIN de seis dígitos é gerado com `secrets.randbelow`; uma restrição única parcial impede colisão entre sessões ativas. Sessões finalizadas e canceladas liberam o PIN. A URL do participante deve ser tratada como convite público, nunca como permissão administrativa.
- Ao criar a sessão, `SessionQuestion` e `SessionChoice` copiam texto e ordem. Edições posteriores na apresentação não alteram o conteúdo histórico. A apresentação precisa estar marcada como pronta e conter perguntas válidas.
- Estados: lobby → pergunta aberta → respostas encerradas → resultados → próxima pergunta aberta ou finalizada. Pode-se avançar de respostas encerradas sem divulgar resultados; cancelamento só ocorre no lobby. A última pergunta exige finalização explícita. Transições inválidas não modificam estado. Apenas modo manual está aceito pelo banco.
- O navegador anônimo guarda em sessão HTTP um identificador e token aleatório; o banco guarda somente o hash do token. Nenhum UUID em URL concede acesso à identidade. Cada voto revalida sessão, participante, pergunta aberta e alternativa da pergunta atual. `UNIQUE(participant, question)` protege voto único, além da transação e bloqueio da sessão.
- O telão é uma página independente acessível somente ao apresentador autorizado, própria para projeção. Resultados públicos aparecem apenas no estado `results`; resposta individual de outros participantes não é mostrada.
- Atualização inicial via HTTP a cada cinco segundos, com revisão monotônica e aviso de falha. Ingresso, votos e transições incrementam revisão. O banco é a fonte de verdade; presença online não é inferida da contagem de inscritos.

## QR e origem

`qrcode==8.2` foi adicionado aos requisitos; instalar **somente no venv DEV** antes de homologar o QR. O SVG é gerado localmente, sem serviço externo. `MIVOTE_PARTICIPATION_BASE_URL` deve conter uma origem absoluta presente em `ALLOWED_HOSTS`. HTTP só é aceito para localhost/127.0.0.1; endereço remoto exige HTTPS. O valor local padrão `http://127.0.0.1:8095` serve apenas ao computador anfitrião; não deve ser anunciado como acessível a celulares. Para testar celulares, preparar origem HTTPS interna e host permitido em configuração revisada, sem publicar o DEV na internet. Sem dependência ou origem válida, a central informa que o QR está indisponível e mantém o PIN.

## Abuso, privacidade e limites

O ingresso por PIN permite até oito consultas **GET ou POST** por minuto por `REMOTE_ADDR`, usando cache Django. O backend em memória atual aplica o limite por processo, sem coordenação entre workers. Antes de exposição pública, usar cache compartilhado confiável, limites por IP e sessão, monitoramento e política de retenção. Não confiar em `X-Forwarded-For` sem proxy validado. Apelido opcional tem no máximo 80 caracteres; evitar dados pessoais. A sessão HTTP depende da política existente de cookies; limpar cookies perde a identidade e permite novo ingresso, portanto voto único é por identidade de navegador, não por pessoa física.

PIN pode ser reutilizado após encerramento; links históricos por PIN podem apontar para sessão posterior. A próxima evolução deverá usar um identificador público estável separado do PIN para histórico. A integridade cruzada de `Response` é validada no serviço sob lock; as FKs e a unicidade estão no banco, mas uma restrição SQL entre tabelas não foi criada. Migração PostgreSQL e concorrência precisam de homologação no banco de testes dedicado antes de uso público.

## Homologação local pelo proprietário

Depois de instalar a dependência no venv e autorizar a migração no banco DEV dedicado, verificar identidade da conexão conforme `DEVELOPMENT_05_1.md`, executar `migrate --plan`, aplicar `migrate` e reiniciar o servidor DEV local. No editor, marcar apresentação válida como pronta e selecionar “Apresentar ao vivo”. Na central, copiar PIN ou link; abrir uma janela privada para o participante; iniciar, votar, encerrar respostas, revelar resultados, avançar e finalizar. Testar recarga, segundo voto, PIN inválido e janela de telão. Não usar PostgreSQL de produção.

## Consolidação 06.1

O proprietário informou homologação no PostgreSQL dedicado com 76/76 testes, `qrcode==8.2` no venv, migração aplicada e uma sessão real “Hábitos Transformadores” concluída com três perguntas, um inscrito e 100% de participação na última pergunta. São evidências reportadas pelo proprietário; esta auditoria usa somente SQLite em memória e não acessa o PostgreSQL persistente. Landing e breadcrumbs foram atualizados. A central distingue inscritos, respostas da pergunta atual ou última e respostas acumuladas. A prévia do telão usa 16:9 no desktop e altura fluida no mobile. Estado encerrado mostra progresso e histórico sem controles de convite; o telão também oculta o PIN ao encerrar. A consulta pública de PIN por GET passou a compartilhar o limite já aplicado ao POST.

## Arquitetura planejada para a Missão 07

- **Channels e Redis:** consumidores ASGI autenticam o apresentador por sessão Django e membership ativa; participante usa a identidade HTTP existente. Grupos devem ser separados por UUID de sessão, com canais distintos para estado público e controle privado. O cliente nunca escolhe tenant ou grupo como autorização. Redis transporta notificações e presença efêmera; PostgreSQL continua fonte de estado e votos.
- **Reconexão:** eventos de mudança estrutural levam `revision` monotônica; notificações transitórias de presença, ingresso e contagem não alteram a revisão. Ao conectar ou reconectar, o cliente busca um snapshot autorizado do estado atual no backend e aplica apenas revisões estruturais posteriores. A consulta HTTP existente permanece fallback com intervalo controlado. Mensagens perdidas ou duplicadas não alteram a verdade persistida.
- **Presença:** heartbeat com expiração curta em Redis mede conexões online, separadamente de inscritos no PostgreSQL. Desconexão não apaga participante nem voto. Política de múltiplas abas, atraso e reconexão deve ser definida antes de contar elegíveis.
- **Elegíveis:** ao abrir uma pergunta, congelar no PostgreSQL o conjunto de participantes elegíveis ou um marcador versionado equivalente. Participantes tardios entram somente na regra explicitamente aprovada. Contar uma resposta válida por participante e pergunta, respeitando a constraint existente.
- **SmartFlow:** após voto ou mudança manual, bloquear a sessão no PostgreSQL, verificar estado, revisão e conjunto de elegíveis, e efetuar no máximo uma transição. Publicar evento apenas após `transaction.on_commit`. O último voto pode encerrar respostas e avançar conforme configuração; após a última pergunta, finalizar segundo política aprovada. Controle manual permanece disponível e usa o mesmo serviço transacional.
- **Temporizador opcional:** prazo persistido no banco e executor idempotente, sem confiar em relógio do navegador. Expiração dispara a mesma decisão transacional do SmartFlow; temporizador isolado não substitui a regra de todos os elegíveis.

Essa seção registra o planejamento da Missão 06.1. A implementação posterior da Missão 07 está descrita em `SMARTFLOW.md`; a homologação de concorrência PostgreSQL e integração Redis ainda depende de autorização expressa.

## Missão 07 — estado no checkout

Channels distribui notificações por grupos separados de apresentador, participante e telão. O cliente consulta o estado HTTP autorizado após conexão e reconexão; revisão monotônica impede regressão visual. Presença online temporária usa TTL, enquanto inscritos, elegíveis e votos permanecem no PostgreSQL. Elegíveis são congelados na abertura da pergunta. Os modos manual, por participação e com prazo opcional estão implementados no serviço transacional. O prazo só avança quando o comando `process_live_deadlines` é executado por operador externo; nenhum serviço foi configurado nesta missão. Os detalhes operacionais, de segurança e limitações estão em `SMARTFLOW.md`.

Na consolidação 07.3, a consulta HTTP autenticada passou a renovar presença mesmo em aba oculta, com TTL próprio, sem duplicar a identidade quando também há WebSocket. Uma pergunta aberta com zero elegíveis oferece recuperação explícita ao apresentador somente se ainda não houver elegíveis ou respostas; o snapshot permanece estável nos demais casos. A interface de participação deixa de atribuir automaticamente a ausência de elegibilidade a ingresso tardio, pois presença expirada também pode ser a causa. Consulte `SMARTFLOW.md` para requisitos de Beta privada.
