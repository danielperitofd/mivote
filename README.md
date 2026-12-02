# MiVote — MVP 1.0

Enquetes de escolha única em tempo real, com frontend estático e backend Supabase.

## 1. Teste local (sem Supabase)
Extraia o ZIP. No terminal, entre na pasta que contém index.html e execute:

```bash
python -m http.server 8080
```

Abra http://localhost:8080. Em Apresentador, abra a sala de exemplo (PIN 482913). Em outra aba, acesse Participar e digite o PIN. Inicie a enquete no painel, vote, revele os resultados e avance. O modo demonstração usa localStorage e não sincroniza celulares. A tela inicial tem gráfico ilustrativo; os resultados das salas começam em zero.

## 2. Supabase
1. Crie um projeto em https://supabase.com/dashboard.
2. Abra SQL Editor > New query. Cole todo o arquivo database/schema.sql e execute uma única vez em um projeto novo.
3. Em Authentication, habilite login por e-mail/senha e Anonymous Sign-Ins. Mantenha confirmação de e-mail para apresentadores. Configure Site URL e Redirect URLs com a URL final do GitHub Pages, incluindo a barra final. O cadastro envia confirmação por e-mail; configure SMTP próprio antes de uso amplo.
4. Em Connect ou Settings > API Keys, copie Project URL e Publishable key. Abra config.js e substitua os dois valores vazios pelos valores copiados. Nunca use secret ou service_role.
5. Para uso público, configure proteção contra abuso (CAPTCHA/Turnstile com token passado à autenticação, limites de requisições, limpeza de usuários anônimos e monitoramento). CAPTCHA não está integrado neste MVP; habilitá-lo sem adaptar o frontend pode impedir o login. O PIN é um convite, não um segredo de alta segurança.

## 3. GitHub Pages
Crie o repositório mivote. Envie index.html, config.js, assets/, database/, README.md e .nojekyll à raiz da branch main. Settings > Pages > Deploy from a branch > main > /(root) > Save. A URL esperada é https://danielperitofd.github.io/mivote/ se esse for o nome do repositório e da conta.

## 4. Teste real
Crie uma conta de apresentador e confirme o e-mail. Crie uma enquete. Abra o telão em outra aba. Em um celular com internet, abra o link/QR ou digite o PIN. Inicie, vote e revele. Confirme que o mesmo usuário não consegue votar novamente na mesma pergunta, que uma sala diferente não pode ser acessada sem entrar e que um participante não consegue controlar a sala. Exporte CSV após a sessão.

## Arquitetura
As tabelas privadas não têm acesso direto de anon/authenticated. RPCs security definer validam identidade, propriedade, fase, opções e associação à sala. A chave pública não é um segredo. O Realtime publica apenas sinais de atualização para os membros autorizados; o frontend busca um estado filtrado. Polling de 3,5 segundos como fallback. Voto único por usuário autenticado e pergunta, não por pessoa física: um novo perfil de navegador pode criar outra identidade. Os resultados individuais não são exibidos. A contagem representa participantes que ingressaram, não conexões online. O telão requer sessão do apresentador no mesmo navegador/perfil. O MVP não inclui cronômetro, nuvem de palavras, ranking, edição após criação ou PWA. Não use para eleições formais ou dados sensíveis sem revisão adicional. Dependências CDN requerem internet para recursos externos. O banco e o fluxo real precisam de teste no projeto Supabase do usuário.
