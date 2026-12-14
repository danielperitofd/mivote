# Preview privado online — Missão 18.3

Estado: **artefatos preparados, sem implantação ou homologação de rede**. O servidor Ubuntu atual tem problemas conhecidos de propriedade de arquivos críticos; não é considerado confiável para produção ou convidados. Os dois hosts usam a mesma aplicação e `mivote_dev_db`, mas o `development.py` local não foi alterado.

## Fronteira de acesso

- Hosts: `mivote-dev.miroutepe.com.br` e `mivote-ceo.miroutepe.com.br`. O segundo redireciona somente `/` para `/ceo/`; a autorização CEO continua exigindo usuário Django ativo, autenticado, staff e superusuário.
- Criar **duas aplicações Cloudflare Access**, cada uma com AUD próprio e política Allow apenas para o e-mail do proprietário. Negar outros usuários, service tokens e Bypass. Proteger todos os caminhos, inclusive `/static/`, `/health/`, `/accounts/`, `/s/`, `/live/`, `/ceo/` e WebSockets. Não definir exceções de path.
- Configurar o Tunnel com `originRequest.access.required=true`, `teamName` e o AUD correspondente para **cada** hostname. A rota final deve responder 404. Isso faz o conector validar o JWT antes de encaminhar. A origem valida novamente assinatura RS256, `iss`, `aud`, expiração e e-mail usando as chaves públicas oficiais do Access; falha fechada se as chaves não puderem ser obtidas. O cache de chaves dura 5 minutos e a consulta tem timeout de 2 segundos. Cabeçalhos de cliente não são tratados como prova suficiente.
- Nginx `127.0.0.1:8097`, Daphne `127.0.0.1:8096`, Redis exclusivo `127.0.0.1:6382`; não expor essas portas externamente. O Tunnel deve apontar somente para Nginx. Não criar outros ingress para o mesmo upstream, nem reutilizar o hostname protegido em outro túnel.
- Sessões Django continuam obrigatórias para apresentador e CEO. Participantes do preview privado também passam pelo Access do proprietário. A futura abertura de participação por PIN a terceiros exige outra arquitetura/política e não faz parte desta missão.

## Configuração e instalação posterior, por operador autorizado

1. Em host confiável, revisar os arquivos em `deploy/preview/` e as unidades existentes. Confirmar portas 8096, 8097 e 6382 livres, propriedade dos diretórios pais, permissões do usuário de serviço e isolamento de outros vhosts. **Não executar estes passos no host atual até corrigir sua integridade.**
2. Criar usuário de serviço `mivote-preview` com privilégios mínimos. O checkout e `.venv` devem ser legíveis, mas não graváveis por esse usuário. Preparar `.preview-staticfiles/` separado dos estáticos locais, com acesso controlado. O template systemd usa o checkout DEV por exigência da missão; antes de uma implantação, evitar atualização de código durante requests e revisar as permissões desse diretório.
3. Instalar `preview.env` a partir de `preview.env.example` fora do Git, propriedade do usuário de serviço, modo 0600. Gerar segredo exclusivo. Informar somente a senha da role `mivote_dev_user`, URL do Redis exclusivo, issuer do Access, os dois AUDs e e-mail autorizado. Não copiar segredos DEMO/PROD. Manter Stripe, PIX, Google OAuth, SMTP real e cadastro público desabilitados.
4. Preparar Redis exclusivo com `redis.conf.example`; conferir senha e porta. Instalar as unidades `mivote-preview-redis.service`, `mivote-preview-daphne.service`, `mivote-preview-deadlines.service` e `.timer` somente após revisão administrativa. O timer usa `OnUnitInactiveSec=1s`, evitando sobreposição da unidade oneshot; medir latência e atrasos reais do processamento.
5. Confirmar identidade PostgreSQL com `scripts/preflight-preview.sh` **como `mivote-preview`**, carregando o arquivo de ambiente por mecanismo do operador. O script apenas consulta identidade do banco, testa cache Redis e executa Django check. Não aplicar migrations antes de backup e autorização específica. O banco já é o DEV persistente; nunca apontar para DEMO, TEST ou PROD.
6. Revisar e instalar Nginx e Tunnel em configuração separada, sem modificar a DEMO. Fazer `collectstatic --settings=config.settings.preview` somente em janela de atualização aprovada. Revisar permissões de leitura do Nginx para os estáticos. Validar os dois Access apps e seus AUDs antes de publicar DNS/rotas.
7. Iniciar Redis, Daphne e timer; validar `systemctl status`, logs sanitizados, `/health/` e `/health/ready/` **através do Access**. Sem token, verificar 403; com token DEV no host CEO, verificar 403; com token correto, verificar redirecionamento `/` → `/ceo/` e bloqueio de usuário comum pelo Django. Verificar WSS, votação, SmartFlow, deadline, estilos e `X-Robots-Tag: noindex`.

## Atualização e rollback

Antes de atualizar, registrar commit, verificar checkout limpo, fazer backup verificável do DEV e inspecionar plano de migrations. Parar timer e Daphne de modo controlado; preservar Redis e banco. Atualizar por release aprovado, instalar dependências em ambiente candidato isolado quando mudarem, aplicar migrations apenas mediante autorização, executar collectstatic e checks, reativar serviços e validar HTTP/WSS/deadlines. Em falha antes de migrations, restaurar código, venv e estáticos anteriores. Após migrations ou escritas novas, **não restaurar banco automaticamente**; manter acesso suspenso e decidir recuperação com backup e impacto sobre dados novos. Não reutilizar o pipeline DEMO sem adaptação formal.

## Limitações

Nenhum serviço, banco, Access app, Nginx ou Tunnel foi configurado ou acessado nesta missão. Validação de JWT e redirecionamento foram testados localmente com chaves fictícias; handshake WSS através de Cloudflare, renovação de chaves, proxy, permissões systemd e operação contínua do scheduler dependem de homologação em infraestrutura confiável. O preview não é uma plataforma pública de testes com convidados.

Referências oficiais: [validação de JWT do Access](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/) e [parâmetro `originRequest.access` do Tunnel](https://developers.cloudflare.com/tunnel/reference/origin-parameters/).
