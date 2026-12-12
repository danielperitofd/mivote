# Missão 13 — Customer Journey & Identity

Identidade: **MiVote · Meu Voto Inteligente**.

## Fluxo implementado

`/` → `/accounts/signup/` (somente quando `MIVOTE_PRESENTER_SIGNUP_OPEN=True`) → e-mail de confirmação Allauth → `/workspace/` → `/primeiros-passos/` → `/presentations/create/`.

O cadastro usa o usuário e o adapter Allauth existentes. Nome, e-mail e senha são validados no servidor. A confirmação do endereço é obrigatória. O sinal de cadastro cria um `CustomerProfile`; somente login com endereço verificado ou acesso ao workspace elegível chama o serviço transacional `provision_personal_tenant`. O serviço preserva tenant, membership e plano preexistentes, recusa suspensão e cria o plano Free somente quando necessário. Usuários anteriores sem perfil não entram compulsoriamente no onboarding. A escolha de finalidade não altera permissões nem benefícios.

O onboarding persiste etapas 1–3: perfil, finalidade e primeiro passo. É possível pular uma etapa opcional ou pausar o fluxo sem marcá-lo como concluído; a área Minha conta oferece retomada. `/minha-conta/` permite editar dados não sensíveis; e-mail e senha continuam nos fluxos Allauth. Quiz/Enquete começam no formulário existente com modalidade pré-selecionada. MiVote Express permanece sob a feature `bulk_question_import` no backend. Participantes continuam acessando `/participar/`, `/s/<pin>/` e rotas de sala/voto sem conta de apresentador.

## Configuração e segurança

O cadastro público e o botão Google são **fechados por padrão** em `config.settings.base`; ambientes online mantêm seus bloqueios próprios. No DEV local, `MIVOTE_DEV_ALLOW_SIGNUP=1` abre somente o cadastro de apresentadores para ensaio; testes isolados habilitam o fluxo por configuração. Para abrir cadastro futuramente, publicar documentos jurídicos oficiais e definir `MIVOTE_LEGAL_VERSION`, `MIVOTE_LEGAL_TERMS_URL` e `MIVOTE_LEGAL_PRIVACY_URL`. Com os três valores, o formulário exige aceite e grava versão e instante. Sem documentos oficiais, a interface informa a pendência; nenhum texto provisório é tratado como termo aprovado. Não ativar cadastro público online antes dessa etapa.

SMTP de produção usa `MIVOTE_PROD_EMAIL_HOST`, `MIVOTE_PROD_EMAIL_PORT`, `MIVOTE_PROD_EMAIL_USER`, `MIVOTE_PROD_EMAIL_PASSWORD` e `MIVOTE_PROD_FROM_EMAIL`, conforme `config.settings.production`. Testes usam e-mail em memória. O Google usa `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET` apenas quando configurado e habilitado; o adapter existente recusa vinculação automática por simples coincidência de e-mail. Nenhuma credencial foi adicionada. Allauth aplica confirmação, recuperação, reenvio e seus controles de taxa; cabe revisar a política de cache compartilhado e entrega de e-mail na infraestrutura definitiva.

## Dados e rotas

Migration aditiva `accounts.0002_customerprofile`: nome de exibição, organização opcional, finalidade, etapa, pausa, conclusão e registro de aceite jurídico. Não coleta CPF, telefone ou nascimento. Rotas novas: `/primeiros-passos/` e `/minha-conta/`, ambas autenticadas; onboarding exige verificação de e-mail e serviço de tenant elegível. Templates novos em `templates/accounts/` e `templates/account/email/`.

## Homologação pendente

### Regressão 13.1 — diferenças entre settings de teste

`config.settings.test` habilita cadastro e Google somente para os testes SQLite. `config.settings.test_postgresql` herda as flags fechadas do `base.py`. Dois testes anteriores pressupunham implicitamente as flags SQLite: o teste de aceite jurídico não criava usuário no PostgreSQL e o teste de cadastro Google recebia `False`. Os cenários agora habilitam explicitamente as flags quando testam cadastro permitido e testam o bloqueio quando estão fechadas. O formulário de e-mail grava usuário, endereço Allauth e `CustomerProfile` atomicamente, inclusive o aceite versionado; o adapter social grava conta e perfil na mesma transação. O sinal de cadastro permanece idempotente para ambos os fluxos. Nenhuma configuração de cadastro online foi aberta. A migration `accounts.0002_customerprofile` permanece aditiva e aceita usuários antigos sem perfil; eles não são forçados ao onboarding.

Aplicar migration em ambiente autorizado e ensaiar cadastro fechado/aberto, confirmação e reenvio, recuperação, login Google com domínio e credenciais reais somente quando fornecidos, onboarding em desktop/tablet/iPhone 11, navegação por teclado, isolamento entre tenants e importação Express negada no Free. Os testes SQLite não comprovam entrega SMTP, callback OAuth, concorrência PostgreSQL nem responsividade visual em navegador real. Não houve operação em banco persistente, envio de e-mail real ou alteração da DEMO.
