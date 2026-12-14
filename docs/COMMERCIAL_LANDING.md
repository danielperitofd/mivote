# Missão 16 — Landing comercial

Identidade: **MiVote · Meu Voto Inteligente**. Implementação no checkout DEV, sem publicação nem homologação visual em navegador real.

## Origem dos dados e limites

- O hero, as representações de telão/celular/ranking e o Try MiVote são exemplos locais identificados como ilustrativos. O Try MiVote contém três perguntas estáticas em `static/js/try-mivote.js`; pontuação, progresso e reinício ocorrem apenas em memória no navegador. Não há chamada de API nem escrita de voto ou sessão.
- Planos, preços, cotas e disponibilidade técnica vêm de `Plan`, `PlanPrice`, `PlanFeature` e `Feature`. Somente planos ativos e publicados aparecem na landing. A seleção moeda/período mostra apenas preços cadastrados e ativos; combinações ausentes não recebem valores inventados. Não há checkout.
- O CTA de cadastro segue `MIVOTE_PRESENTER_SIGNUP_OPEN`. Cadastro permanece fechado por padrão. O acesso público por PIN permanece independente da conta do apresentador.
- Prova social usa exclusivamente `public_social_proofs()` e a rota `social_logo`; sem marcas aptas, a seção não é renderizada. Apenas logos aprovadas, autorizadas, visíveis e reprocessadas podem ser servidas. Respostas de imagem usam `no-store, no-cache, must-revalidate`; revogação passa a retornar 404. Caches intermediários devem respeitar essa política.

## Imagens institucionais

`validated_logo` decodifica PNG/WebP estáticos com Pillow, limita upload a 256 KB, dimensões a 2000 × 2000 e 4 milhões de pixels, regrava como PNG RGB/RGBA e remove metadados. Animações, SVG, arquivos truncados e corrompidos são rejeitados. A migration `billing.0005_socialproof_logo_processed` adiciona `logo_processed=False` para todos os registros anteriores, mantendo logos antigas privadas. Para voltar a publicar uma marca antiga, o CEO deve verificar autorização e reenviar imagem válida para reprocessamento. Não há reprocessamento automático de bytes legados.

Dependência fixada: `Pillow==13.0.0`. A [matriz oficial](https://pillow.readthedocs.io/en/stable/installation/python-support.html) inclui Python 3.12; as [notas oficiais da versão 13.0.0](https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html) e os [avisos de segurança](https://github.com/python-pillow/Pillow/security/advisories) registram correções das vulnerabilidades identificadas na revisão. O processamento aceita somente PNG/WebP, verifica e decodifica integralmente, trata avisos de descompressão como erro, limita bytes e pixels, rejeita animações e arquivos truncados, regrava como PNG sem metadados e mantém transparência. A compatibilidade operacional ainda exige instalação e testes com o wheel oficial em ambiente descartável. Em futura implantação, baixar o wheel oficial em ambiente confiável, conferir seu hash publicado no PyPI, instalar no ambiente candidato isolado, executar os testes de imagem e somente então seguir o procedimento de release aprovado. O pipeline existente bloqueia alterações de dependências; não o contornar.

## SEO e acessibilidade

Título, descrição, Open Graph e favicon local estão definidos. `RobotsPolicyMiddleware` define `X-Robots-Tag: noindex, nofollow` por padrão, incluindo rotas privadas e ambientes não comerciais. Indexação de landing/planos somente seria possível com `MIVOTE_PUBLIC_INDEXING_ENABLED=True`, `DEBUG=False` e aprovação operacional futura. Nenhum rastreador externo foi incluído. FAQ usa `details/summary`; o Try MiVote usa botões nativos, alvo de toque e `aria-live` moderado. Navegação mobile inclui estado expandido e fechamento por Escape.

## Homologação pendente

Conferir em navegador real as larguras 320, 375, 390, 414, 768, 1024 e 1440 px; reflow, contraste, foco, navegação por teclado, FAQ, seleção de preços e conclusão do jogo. Conferir Open Graph com host HTTPS definitivo. Ensaiar a migration e instalação Pillow em ambiente isolado antes de implantação. Não usar a DEMO atual como prova de prontidão comercial.

Na validação local da Missão 16, Google Chrome headless não iniciou por restrição de socket da sandbox; Firefox headless tentou criar um diretório fora do espaço gravável. A sandbox não foi desabilitada. Aquela suíte utilizou Pillow 10.2.0 do sistema por um caminho temporário em `/tmp`; esse resultado não valida Pillow 13.0.0. Na Missão 16.1, a tentativa de instalar o wheel oficial em venv descartável falhou por ausência de resolução DNS na sandbox. A versão 13.0.0 permanece sem validação de execução neste ambiente até que o pacote oficial esteja disponível por via autorizada.

## Homologação complementar — 13/12/2026

Pillow 13.0.0 instalado oficialmente no ambiente virtual DEV. Suíte PostgreSQL: 218 testes, 216 aprovados e 2 ignorados. Os dois testes Redis foram aprovados separadamente. Nenhuma falha ou erro. A inspeção visual e a implantação permanecem pendentes.
