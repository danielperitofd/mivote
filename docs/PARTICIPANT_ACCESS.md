# Acesso de participantes por PIN ou QR — arquitetura para infraestrutura confiável

**Estado:** preparação no checkout DEV. A política Cloudflare Access atual continua protegendo o host inteiro. Nenhuma exceção foi aplicada ao Cloudflare, Nginx ou demonstração. O servidor atual não deve ser liberado a terceiros devido às permissões do Ubuntu.

## Fronteira de acesso

O PIN localiza uma sessão aberta; **não** autentica o apresentador nem autoriza voto sozinho. O POST de ingresso cria `Participant` e guarda na sessão Django um identificador mais token aleatório. `browser_participant()` consulta o registro da mesma sessão e compara o hash do token. Sala, status HTTP, voto e handshake WebSocket exigem essa identidade. O voto ainda exige pergunta aberta, elegibilidade congelada, alternativa da pergunta atual e unicidade no PostgreSQL. O QR contém apenas o link HTTPS de ingresso. Nenhum cadastro, e-mail, Google ou Cloudflare OTP é parte do fluxo de participante pretendido.

| Caminho | Método | Uso público previsto | Controle no Django |
| --- | --- | --- | --- |
| `/participar/` | GET | Formulário de PIN | Sem login; sem sessão de participante ainda |
| `/s/<PIN>/` | GET | Link/QR e formulário de ingresso | PIN válido e sessão ativa; limite de tentativas |
| `/s/<PIN>/` | POST | Ingresso com apelido opcional | CSRF, limite, PIN, estado; cria identidade e cookie |
| `/s/<PIN>/room/` | GET | Lobby, pergunta, confirmação, resultados autorizados | Identidade da sessão verificada |
| `/s/<PIN>/status/` | GET | Fallback HTTP e renovação de presença | Mesma identidade; não retorna votos individuais |
| `/s/<PIN>/vote/` | POST | Voto | Identidade, CSRF, elegibilidade, estado, escolha e UNIQUE |
| `/ws/participant/<UUID>/` | Upgrade WSS | Snapshot, eventos, heartbeat e presença | `Origin`, cookie Django, identidade e revalidação contínua; somente leitura |

O formulário inicial envia para `/s/000000/`, usando o PIN do corpo; o backend valida esse PIN antes de localizar a sessão. Assim, uma regra de caminho `/s/*` deve cobrir também esse POST. O fallback HTTP consulta `/s/<PIN>/status/` e recarrega a sala quando a revisão oficial aumenta. Conexões WebSocket não enviam votos.

### Recursos estáticos necessários

`templates/base.html` carrega `/static/css/design-system.css`, `/static/css/components.css`, `/static/css/pages.css`, `/static/css/extended.css`, `/static/css/editor.css`, `/static/css/application.css` e `/static/js/application.js`. O participante usa `/static/brand/logo.webp`. Não há CDN nem imagem externa necessária para ingresso; o QR é SVG gerado localmente e embutido na central privada do apresentador. Uma exceção estática deve abranger **somente esses arquivos** ou um bundle público de participante após separação futura. Não tornar mídia enviada por usuários pública por analogia com `/static/`.

### Caminhos que devem continuar protegidos

`/workspace/*`, `/presentations/*`, `/live/*` (inclusive criação, configuração, controle, telão e status), `/ws/live/*` (apresentador e telão), `/accounts/*`, `/admin/*`, `/ceo/*`, `/resultados/*`, `/health/*` e demais páginas não listadas. A página `/` e `/planos/` não são dependências do participante. O logo da entrada retorna a `/participar/`. Mesmo que uma regra de borda falhe, Django mantém `login_required`, membership e isolamento por tenant nas ações privadas; o Access é uma camada adicional.

## Política Cloudflare futura — proposta, não aplicada

1. Manter uma aplicação Access de raiz para `mivote.miroutepe.com.br/*` com **Allow** restrito a apresentadores autorizados. Não usar `Include Everyone` nessa aplicação.
2. Na infraestrutura confiável, criar aplicações por caminho **mais específicas**, com Bypass `Everyone` somente para `/participar/`, `/s/*`, `/ws/participant/*` e os oito recursos estáticos listados. Conferir na interface do Access a correspondência de barras finais e subcaminhos; `/s/*` precisa alcançar `room/`, `status/` e `vote/`. Os caminhos privados `/live/*` e `/ws/live/*` não podem estar em nenhuma exceção.
3. Testar a precedência da aplicação mais específica sobre a raiz, inclusive acesso sem cookie `CF_Authorization`. Bypass dispensa o Access e seus logs para o tráfego correspondente; conservar WAF/limites de borda e observabilidade da aplicação sem registrar cookies, PINs, tokens ou votos. Nunca usar uma exceção ampla de host ou `/ws/*`.
4. Confirmar que o Tunnel e o Nginx encaminham HTTP e Upgrade WSS à mesma aplicação, preservam `Host` e protocolo HTTPS confiáveis e mantêm a origem direta inacessível. Cloudflare Access não substitui CSRF, identidade Django ou autorização multi-tenant.

Cloudflare documenta [aplicações por caminho e precedência da regra mais específica](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/app-paths/) e [Bypass por caminho](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/common-policies/). A [documentação de políticas](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/) alerta que Bypass desativa os controles e logs do Access no tráfego correspondente. A correspondência exata das regras deve ser ensaiada antes de qualquer mudança ativa.

## Gates de segurança e operação

- **Rate limiting:** ingresso tem limite por navegador (cookie CSRF) e limite amplo por peer; handshake tem limite amplo por peer ASGI e limite restrito por identidade já autorizada. Em Beta/Demo, Redis dedicado fornece cache compartilhado. Atrás de Tunnel/Nginx, `REMOTE_ADDR`/`scope['client']` podem representar o proxy; o limite amplo protege a origem sem bloquear três convidados por compartilharem loopback. Cookies podem ser renovados por um atacante, portanto o limite amplo e um limite de borda continuam necessários. Não se aceita `CF-Connecting-IP` ou `X-Forwarded-For` indiscriminadamente. Antes de qualquer Bypass, definir e testar uma cadeia de IP real confiável no proxy e complementar com limite de borda.
- **Sessão anônima:** cookies Django `Secure`, `HttpOnly` e `SameSite=Lax`; CSRF permanece obrigatório em POST. Um convidado sem cookie de participante deve receber 404 na sala/status e não abrir o socket, mesmo conhecendo PIN e UUID.
- **Origem e isolamento:** `AllowedHostsOriginValidator`, revalidação de sessão no consumer, grupos separados por UUID interno e audiência, consultas por tenant nas ações privadas. PIN/UUID nunca são credenciais administrativas. Revisar revogação e encerramento da sessão.
- **Integridade:** elegibilidade persiste ao abrir a pergunta, desconexão não a altera, resposta única é imposta pelo banco. A presença Redis é temporária, nunca fonte dos votos.
- **Capacidade:** ensaiar muitos acessos simultâneos, limite de conexões, reconexão e perda do Redis. A liberação a terceiros exige infraestrutura íntegra, HTTPS/WSS real, backup/restauração e logs minimizados.

## Roteiro de homologação futura

Em ambiente confiável e autorizado, usar navegador sem sessão Access: GET `/participar/` e GET/POST `/s/<PIN>/` devem funcionar sem OTP; o ingresso deve criar cookie Django. A sala e status devem funcionar somente nesse navegador. O WSS `/ws/participant/<UUID>/` deve retornar 101, enviar snapshot e acompanhar eventos; o POST de voto deve registrar exatamente uma resposta. Em outro navegador sem identidade, sala/status/socket devem falhar. Tentar `/workspace/`, `/presentations/`, `/live/`, `/ws/live/<UUID>/presenter/` e `/admin/` sem autorização: todos devem permanecer bloqueados no Access. Repetir com três participantes independentes antes da abertura e um tardio; verificar elegibilidade, SmartFlow e fallback HTTP. Confirmar que o IP de origem direto continua 403.
