# Missão 08 — estabilização e homologação mobile

## Fatos observados no checkout

- A identidade do participante está vinculada a cookie de sessão Django e token aleatório; o voto é validado no backend contra o snapshot de elegibilidade. Participantes que ingressam depois da abertura não entram no conjunto da pergunta atual. Este comportamento é intencional.
- O fallback HTTP atualiza a presença usando a mesma identidade, e o estado oficial é recuperado por revisão. A central permite incluir os presentes apenas quando a pergunta foi aberta sem elegíveis ou votos.
- O cliente anterior não limitava o tempo de um handshake WebSocket `CONNECTING` nem de uma consulta `fetch`. Um pedido pendente podia manter a indicação “Conectando em tempo real…” e bloquear novas consultas HTTP. Depois de oito falhas, também não havia nova tentativa WebSocket até mudança de visibilidade da página.
- Os testes locais verificam HTTP, voto único e isolamento. **Não houve acesso à instalação demo, Cloudflare, Nginx, Redis ou banco persistente nesta missão.** Logo, a causa de eventual falha WSS no caminho externo ainda não está comprovada.

## Correções locais

- Handshake e consulta HTTP têm prazo de oito segundos; o fallback começa imediatamente e continua durante reconexão. Após oito tentativas, a reconexão WSS prossegue em baixa frequência. O indicador distingue WSS, HTTP e indisponibilidade.
- O editor mobile apresenta Perguntas, Editar e Prévia em abas; no desktop mantém os três painéis. Configurações da apresentação ficam em seção separada. Enunciado e alternativas existentes usam um único POST transacional, com validação e autorização por tenant. Adição, remoção e ordenação permanecem operações separadas.
- A lista de apresentações mantém tabela no desktop e cards em mobile. Cabeçalho, menu de conta, navegação retrátil, participante e dashboard receberam ajustes de densidade, leitura e toque.

## Homologação segura na demonstração

Após revisão e implantação **manual autorizada** do release no checkout independente, preservar backup e roteiro de rollback. Não copiar dados nem segredos entre ambientes.

1. Conferir que Daphne escuta somente `127.0.0.1:8083`; Nginx encaminha `Upgrade` e `Connection` ao upstream e sobrescreve `Host` e `X-Forwarded-Proto`. Confirmar `ALLOWED_HOSTS`, cookies Secure, Redis dedicado e a política Cloudflare Access. Testar sem credenciais que o acesso direto à origem continua 403.
2. Em um iPhone 11 autorizado pelo Access, abrir a sessão pelo link HTTPS. Nas ferramentas de rede do navegador ou log de rede controlado, verificar `/ws/participant/<uuid>/` com resposta **101 Switching Protocols**. Se receber 302/403, investigar Access/Origin/cookie; se receber 404, revisar rota do proxy; se ficar pendente, verificar Upgrade e timeouts. Não registrar cookies, PINs ou tokens em logs compartilhados.
3. Entrar no lobby **antes** de o apresentador iniciar. Verificar “Conectado em tempo real” ou “Conectado via HTTP”; o apresentador deve ver um inscrito e um conectado. Iniciar e conferir elegível = 1. A pergunta deve aparecer sem recarregar ou após ressincronização HTTP; votar uma vez e confirmar contagem = 1. Repetir com três navegadores independentes e SmartFlow.
4. Abrir um quarto navegador após a pergunta começar: deve aguardar a próxima. Recarregar um participante elegível: ele continua elegível e não ganha voto extra. Desligar WSS no navegador de teste: HTTP deve atualizar estado e presença; restaurar WSS e verificar reconexão. Testar lobby sem elegíveis e recuperação explícita na central.
5. Verificar em 320, 375, 390, 414, 430, 768, 1024 e 1440 px: sem rolagem horizontal, texto legível, controles visíveis e alvos de toque. Validar iPhone 11 real em 414 × 896 CSS px. Testar teclado e foco no desktop.

**Gate de liberação:** não declarar WSS homologado nem publicar para terceiros antes de obter handshake 101, presença e voto real pelo caminho HTTPS/Cloudflare, além de corrigir a integridade do Ubuntu. O ambiente atual permanece restrito ao proprietário.
