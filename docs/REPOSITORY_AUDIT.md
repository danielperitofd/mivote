# Auditoria inicial do repositório — 2026-12-06

## Escopo e evidência

O diretório de trabalho foi informado como `/var/www/mivote_server`, mas não pôde ser confirmado por `pwd`: o executor local falhou antes do comando com `bwrap: loopback: Failed RTM_NEWADDR: Operation not permitted`. Pelo mesmo motivo, branch, status, diff, conteúdo local, serviços, banco e configuração do servidor **não foram verificados**. Não se deve assumir que o checkout local corresponde ao remoto.

Fonte examinada: árvore e arquivos da branch `main` do repositório GitHub `danielperitofd/mivote`, árvore `a61f3b5a7f2d0b352f093361becf32322395a4fc`. A consulta da árvore `mivote-3.0-django` retornou 404; é necessário confirmar localmente se a branch existe, está selecionada e contém alterações ainda não publicadas. Nenhum dado foi modificado no GitHub.

## Inventário remoto observado

| Arquivo | Conteúdo e potencial de reaproveitamento |
| --- | --- |
| `README.md` | Documenta MVP 1.0, modo demonstração, configuração Supabase e limitações; base para inventário e roteiro de migração. |
| `index.html` | Shell estático, navegação, logo e dependências CDN Supabase e QR; conteúdo e fluxo servem de referência, integração deve ser substituída. |
| `assets/app.js` | SPA sem framework com landing, autenticação por e-mail, organizações, editor de escolha única, sala, PIN, telão, votação, resultados, QR e CSV. Reaproveitar regras e textos após revisão, sem transportar autorização ao cliente. |
| `assets/style.css` e `assets/logo.webp` | Marca, cor roxa e padrões visuais iniciais. Logo requer validação de direitos e versões acessíveis; CSS deve evoluir ao design system. |
| `config.js` | URL e chave pública publishable do Supabase no cliente. Remover essa dependência na nova versão; revisar exposição e histórico do repositório antes de publicar qualquer configuração nova. Não confundir chave pública com segredo de servidor. |
| `database/schema.sql` | Esquema Supabase com tenants, membros, administradores globais, salas, participantes, votos, sinais, RLS e RPCs `security definer`. Fonte para mapear entidades e regras, não migração direta executável no Django. |

Não há manifesto Python, projeto Django, suíte de testes ou automação de deploy nessa árvore remota. Isso não prova ausência desses itens no checkout local.

## Funcionalidades existentes na fonte remota

- Demonstração local por `localStorage`, PIN de exemplo e dados ilustrativos, sem sincronização entre dispositivos.
- Modo Supabase por configuração, autenticação de apresentador por e-mail e participantes anônimos, tenants e papéis `admin`, `presenter`, `analyst` no esquema SQL.
- Sala com fases lobby, votação aberta, resultados e encerramento; PIN e QR; voto único por identidade autenticada e pergunta; exportação CSV.
- Realtime por sinais e polling de fallback segundo README. A contagem de membros não mede conexões ativas.

O README afirma que cronômetro, nuvem de palavras, ranking, edição após criação e PWA não existem no MVP. Não há evidência de Google OAuth, cobrança, planos ou autoaprovisionamento de tenant no material remoto examinado.

## Riscos e lacunas

1. **Migração de identidade:** IDs de `auth.users` do Supabase não se tornam automaticamente usuários Django. Projetar associação verificada por e-mail e política de conflitos, sem assumir equivalência de identidades anônimas.
2. **Integridade de dados:** perguntas estão em JSONB e votos usam índice de pergunta e alternativa. Congelar esquema legado, extrair com IDs e ordem, validar contagens e preservar cópia imutável antes de transformar.
3. **Voto duplicado:** unicidade atual é por usuário Supabase e pergunta, não por pessoa física. Nova política de participação precisa explicitar alcance e proteção contra abuso sem prometer identidade civil.
4. **Segurança:** RPCs `security definer` exigem revisão especializada; nova implementação deve comprovar isolamento por tenant, autorização por ação, concorrência e prevenção de IDOR.
5. **Dependência e disponibilidade:** frontend remoto depende de CDN e Supabase; capacidade, backups, observabilidade e recuperação da nova instalação não foram verificados.
6. **Marketing:** hero remoto contém contagem ilustrativa. Na nova landing, exemplos devem ser rotulados e não apresentados como métrica real.
7. **Operação:** não foi possível confirmar versões, portas, uso de memória, serviços, Nginx, Redis, PostgreSQL ou Docker localmente. Nenhuma escolha operacional final deve preceder essa inspeção.

## Estratégia de migração sem perda de dados

1. Inventariar checkout local e ambiente por comandos de leitura, confirmar branch e alterações preexistentes.
2. Obter autorização e acesso apropriados para inventário somente leitura da instância Supabase real, contagens por tabela, tamanho e política de retenção; não deduzir dados reais do SQL versionado.
3. Definir mapeamento versionado de usuários, tenants, salas, perguntas, participantes e votos. Registrar identificadores legados em campos de referência únicos; decidir tratamento de contas anônimas e consentimentos.
4. Fazer exportação consistente e backup protegido. Ensaiar importação em ambiente isolado com logs sem dados pessoais, checksums e reconciliação de totais, perguntas e votos.
5. Validar acesso cruzado, histórico e relatórios com amostras autorizadas. Executar restauração de teste e plano de rollback.
6. Operar versão antiga em paralelo até homologação funcional, aprovação do proprietário e janela de corte. Definir congelamento de gravações ou sincronização incremental antes do corte para não perder votos.

## Verificações originalmente pendentes

Confirmar localmente `pwd`, `git branch --show-current`, `git status --short`, inventário com `rg --files`, `git diff --stat` e leitura de arquivos locais. A auditoria deve ser atualizada depois dessas verificações e da inspeção de infraestrutura somente leitura.

## Complemento local — Missão 02, 2026-12-06

**Fatos observados antes da implementação:** `pwd` confirmou `/var/www/mivote_server`; branch `mivote-3.0-django`; `git status --short` mostrou apenas `?? AGENTS.md` e `?? docs/`; `git diff --stat` não mostrou alterações rastreadas. `git ls-files` listou somente `README.md`, `index.html`, `config.js`, `assets/app.js`, `assets/style.css`, `assets/logo.webp` e `database/schema.sql`. Python local: 3.12.3. O diretório não tinha projeto Django rastreado.

**Código local lido:** `README.md` descreve MVP 1.0 com modo demonstração e Supabase. `index.html` carrega Supabase e QR via CDN e usa `assets/logo.webp`. `assets/app.js` contém demonstração em `localStorage`, autenticação Supabase e RPCs para tenants, salas, votos e relatórios. `database/schema.sql` define tabelas de tenants, membros, salas, participantes, votos e sinais, RLS e funções `security definer`. O arquivo SQL comenta MiVote 2.0 enquanto o README chama o frontend de MVP 1.0; a versão do legado precisa ser reconciliada na migração. `config.js` contém URL e chave publishable do Supabase; seu conteúdo não foi copiado para a aplicação nova nem reproduzido nesta auditoria. Nenhum dado real da instância Supabase foi inspecionado.

**Hipóteses ainda não verificadas:** estado dos serviços, Redis, capacidade, backups, credenciais Google, bancos e configuração de proxy foram informados pelo proprietário, mas não inspecionados nesta missão. Não houve acesso a PostgreSQL, Nginx, Cloudflare ou serviços.

**Após a implementação:** a fundação Django foi adicionada em módulos separados. O legado rastreado não foi modificado. Veja `FOUNDATION.md` para decisões, verificações e riscos. A existência do código local confirma as características descritas acima; não confirma dados ou comportamento da instância em produção.
