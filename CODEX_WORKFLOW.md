# Codex Workflow — SEO Spider Pro

---

## Regra Principal

Uma fase por conversa. Nunca avance automaticamente.
Só inicie a próxima fase após aprovar explicitamente a anterior.

---

## Critério de Aprovação de Fase

Uma fase só está concluída quando:

- O código executa sem erros
- Todos os testes passam (`pytest` com saída limpa)
- O README foi atualizado
- Não há `print()` em código de produção
- Nenhuma função ultrapassa 50 linhas

---

## Prompt — Fase 0: Estrutura Inicial

```
Leia o arquivo PLANEJAMENTO_SEO_SPIDER.md.

Execute exclusivamente a FASE 0.

Crie a estrutura completa do projeto conforme a seção "Arquitetura de Diretórios" do planejamento.

Tarefas obrigatórias:

1. Criar todos os diretórios e arquivos __init__.py vazios conforme a arquitetura
2. Criar requirements.txt com as dependências: typer[all], rich, aiohttp, beautifulsoup4, lxml, sqlalchemy, alembic, openpyxl, jinja2, pydantic-settings, structlog, python-dotenv
3. Criar requirements-dev.txt com: pytest, pytest-asyncio, pytest-cov, ruff, black, httpx
4. Criar .env.example com todas as variáveis da seção "Configuração via .env" do planejamento
5. Criar .gitignore adequado para Python (incluir .env, data/, exports/, __pycache__, .pytest_cache)
6. Criar main.py com CLI via Typer contendo os comandos: crawl (recebe URL e opções), report (recebe crawl_id), status (recebe crawl_id), version
7. Criar README.md com: descrição do projeto, requisitos, instalação, uso dos comandos CLI com exemplos
8. Criar tests/unit/test_cli.py com testes dos comandos CLI usando Typer test runner

Restrições:
- Não implemente nenhuma lógica de crawl
- Não implemente banco de dados
- Os comandos CLI podem retornar mensagens placeholder ("Em desenvolvimento...")
- Use structlog para logging, nunca print()

Ao finalizar:
1. Liste todos os arquivos criados com seus caminhos
2. Mostre a saída de: python main.py --help
3. Mostre a saída de: pytest tests/ -v
4. Explique a estrutura de diretórios

Pare após concluir. Não implemente a Fase 1.
```

---

## Prompt — Fase 1: Crawler Assíncrono

```
Leia o arquivo PLANEJAMENTO_SEO_SPIDER.md.
Use Docker para validar. Não dependa do Python instalado no Windows.

Execute exclusivamente a FASE 1.

Implemente o crawler assíncrono em app/crawler/.

Tarefas obrigatórias:

1. app/crawler/url_utils.py
   - Função normalize_url(url, base_url) → str: resolve URLs relativas, remove fragmentos (#), normaliza trailing slash, lowercase no domínio
   - Função is_valid_url(url) → bool: valida esquema http/https, descarta mailto/tel/javascript
   - Função is_internal_url(url, base_domain) → bool: compara domínio base
   - Função extract_domain(url) → str

2. app/crawler/robots.py
   - Classe RobotsCache com método async is_allowed(url, user_agent) → bool
   - Cache em memória por domínio (não rebaixa o robots.txt a cada request)
   - Usar urllib.robotparser

3. app/crawler/fetcher.py
   - Classe Fetcher com método async fetch(url) → dict com campos: url, status_http, content_type, html, response_time_ms, size_bytes, redirect_url, error
   - Configuração via settings: timeout, user_agent, max_retries, delay_ms
   - Retry automático com backoff exponencial (tentativas: 1s, 2s, 4s)
   - Headers: User-Agent configurável, Accept-Language: pt-BR
   - Não lançar exceções para 4xx/5xx — retornar no dict com status correto

4. app/crawler/engine.py
   - Classe CrawlEngine com método async crawl(start_url) → list[dict]
   - Fila assíncrona com asyncio.Queue
   - Controle de profundidade máxima (MAX_DEPTH do .env)
   - Controle de concorrência (MAX_CONCURRENT_REQUESTS do .env)
   - Controle de URLs já visitadas (set)
   - Limite total de URLs (MAX_URLS do .env)
   - Respeitar robots.txt via RobotsCache
   - Extrair links do HTML apenas para encontrar próximas URLs (use regex simples: re.findall para href — o parser SEO real vem na Fase 3)
   - Log estruturado de progresso a cada 10 URLs processadas

5. Integrar o comando `crawl` no main.py para usar o CrawlEngine e mostrar progresso com Rich progress bar

6. tests/unit/test_url_utils.py — testes para todas as funções de url_utils
7. tests/unit/test_fetcher.py — testes com aiohttp MockServer ou aresponses
8. tests/integration/test_engine.py — teste de crawl completo usando servidor HTTP mock local (usar pytest-httpserver ou aiohttp test server)

Restrições:
- Não implemente banco de dados (armazene resultados em lista em memória)
- Não implemente parser SEO (não extraia title, meta, h1 etc.)
- A extração de links no engine é apenas para descobrir próximas URLs, não para análise
- Use structlog para todos os logs

Ao finalizar:
1. Liste arquivos criados e alterados
2. Mostre: python main.py crawl https://teatrinetv.com.br --max-urls 5 --depth 2
3. Mostre saída do pytest com cobertura: pytest tests/ -v --cov=app/crawler
4. Explique decisões técnicas (por que asyncio.Queue, por que backoff exponencial etc.)

Pare após concluir. Não implemente a Fase 2.
```

---

## Prompt — Fase 2: Persistência SQLite

```
Leia o arquivo PLANEJAMENTO_SEO_SPIDER.md.
Use Docker para validar. Não dependa do Python instalado no Windows.

Execute exclusivamente a FASE 2.

Implemente a camada de persistência em app/storage/.

Tarefas obrigatórias:

1. app/storage/database.py
   - Engine SQLAlchemy a partir de DATABASE_URL do .env
   - Session factory com context manager get_session()
   - Função init_db() que cria as tabelas
   - Suporte a SQLite (MVP) e PostgreSQL (futuro) sem mudar código

2. app/storage/models.py — implemente os modelos exatamente conforme a seção "Modelos de Dados" do planejamento:
   - Crawl: id, url_base, status (enum: pending/running/done/error), total_urls, created_at, finished_at, config_json
   - Page: todos os campos do planejamento com tipos corretos (String, Integer, Float, Boolean, DateTime, ForeignKey)
   - Issue: id, page_id, crawl_id, tipo, severidade (enum: critical/warning/info), descricao, created_at
   - Link: id, crawl_id, source_url, target_url, anchor_text, rel, is_internal
   - Image: id, page_id, src, alt, title, width, height, missing_alt

3. app/storage/repositories.py — padrão Repository:
   - CrawlRepository: create, get_by_id, update_status, finish
   - PageRepository: create, get_by_url, get_by_crawl_id, bulk_create
   - IssueRepository: create, get_by_crawl_id, get_by_page_id
   - LinkRepository: bulk_create, get_by_crawl_id
   - ImageRepository: bulk_create, get_by_page_id

4. Integrar CrawlEngine (Fase 1) para salvar resultados no banco ao final do crawl
5. Atualizar comando `crawl` no CLI para mostrar crawl_id ao finalizar
6. Criar migração inicial com Alembic: alembic init alembic + primeira migration

7. tests/unit/test_repositories.py — testes usando SQLite em memória (sqlite:///:memory:)
8. tests/integration/test_storage.py — teste de fluxo completo: criar crawl → salvar pages → consultar issues

Restrições:
- Não implemente parser SEO
- Não implemente relatórios
- Pages salvas nesta fase têm apenas campos do crawler (url, status_http, response_time_ms, size_bytes, crawl_depth) — os campos SEO ficam nulos por ora

Ao finalizar:
1. Liste arquivos criados e alterados
2. Mostre: python main.py crawl https://teatrinetv.com.br --max-urls 5
3. Mostre: python main.py status <crawl_id>
4. Mostre saída do pytest: pytest tests/ -v --cov=app/storage
5. Mostre o schema SQL gerado pelo Alembic

Pare após concluir. Não implemente a Fase 3.
```

---

## Prompt — Fase 3: Parser SEO

```
Leia o arquivo PLANEJAMENTO_SEO_SPIDER.md.
Use Docker para validar. Não dependa do Python instalado no Windows.

Execute exclusivamente a FASE 3.

Implemente os parsers em app/parser/.

Tarefas obrigatórias:

1. app/parser/seo_parser.py — Classe SEOParser com método parse(html, url) → dict contendo:
   - title: texto do <title>
   - title_length: len(title)
   - meta_description: conteúdo do <meta name="description">
   - meta_description_length: len(meta_description)
   - canonical: href do <link rel="canonical">
   - h1: texto do primeiro <h1>
   - h1_count: total de <h1> na página
   - h2_count: total de <h2> na página
   - meta_robots: conteúdo do <meta name="robots">
   - lang: atributo lang do <html>
   - indexable: True se meta_robots não contiver "noindex"
   - og_title, og_description, og_image: Open Graph básico
   - schema_types: lista de @type encontrados em JSON-LD

2. app/parser/link_parser.py — Classe LinkParser com método parse(html, base_url) → list[dict]:
   - Para cada <a href>: source_url, target_url (normalizado), anchor_text, rel, is_internal
   - Ignorar: âncoras vazias (#), javascript:, mailto:, tel:

3. app/parser/image_parser.py — Classe ImageParser com método parse(html, page_url) → list[dict]:
   - Para cada <img>: src (absoluto), alt, title, width, height
   - missing_alt: True se alt ausente ou vazio

4. Integrar parsers na pipeline do CrawlEngine:
   - Após cada fetch, rodar SEOParser, LinkParser, ImageParser
   - Salvar campos SEO na tabela Page
   - Salvar links na tabela Link
   - Salvar imagens na tabela Image

5. tests/unit/test_seo_parser.py — testes com HTML fixtures em tests/fixtures/
   Crie os fixtures: page_sem_title.html, page_com_noindex.html, page_com_canonical.html, page_completa.html
6. tests/unit/test_link_parser.py — testes com links internos, externos, relativos, fragmentos
7. tests/unit/test_image_parser.py — testes com imagens com e sem alt

Restrições:
- Parsers não devem fazer requests HTTP
- Parsers recebem HTML como string, retornam dicts
- Não implemente análise de duplicatas (isso é Fase 4)
- Use BeautifulSoup4 com parser lxml

Ao finalizar:
1. Liste arquivos criados e alterados
2. Mostre exemplo de dict retornado pelo SEOParser para uma página real
3. Mostre: pytest tests/ -v --cov=app/parser
4. Explique decisões: por que lxml, como extrai JSON-LD, como trata ausência de campos

Pare após concluir. Não implemente a Fase 4.
```

---

## Prompt — Fase 4: Analisador SEO

```
Leia o arquivo PLANEJAMENTO_SEO_SPIDER.md.
Use Docker para validar. Não dependa do Python instalado no Windows.

Execute exclusivamente a FASE 4.

Implemente o analisador em app/analyzer/.

Tarefas obrigatórias:

1. app/analyzer/rules.py — Classe SEORules carregada via pydantic-settings:
   - TITLE_MIN_LENGTH = 30
   - TITLE_MAX_LENGTH = 60
   - DESCRIPTION_MIN_LENGTH = 70
   - DESCRIPTION_MAX_LENGTH = 160
   - Todas as regras devem ser sobrescritíveis via .env

2. app/analyzer/seo_analyzer.py — Classe SEOAnalyzer com método analyze(crawl_id) → list[Issue]:
   Detecte e crie Issue para cada problema abaixo, com severidade correta:

   critical:
   - title_missing: página sem title
   - h1_missing: página sem H1
   - canonical_self_referencing_wrong: canonical aponta para URL diferente da página
   - status_4xx: páginas com status 400-499
   - status_5xx: páginas com status 500-599
   - noindex_in_sitemap: página com noindex mas presente no sitemap (Fase 6 integra, prepare o tipo)

   warning:
   - title_duplicate: mesmo title em duas ou mais páginas
   - title_too_short: title < TITLE_MIN_LENGTH
   - title_too_long: title > TITLE_MAX_LENGTH
   - description_missing: sem meta description
   - description_duplicate: mesma description em duas ou mais páginas
   - description_too_short: description < DESCRIPTION_MIN_LENGTH
   - description_too_long: description > DESCRIPTION_MAX_LENGTH
   - h1_multiple: mais de um H1 na página
   - canonical_missing: sem tag canonical
   - redirect_chain: redirecionamentos em cadeia (3+)

   info:
   - page_not_indexable: meta robots com noindex (mas sem outros problemas)
   - image_missing_alt: imagens sem atributo alt

3. Salvar todos os Issues na tabela Issue via IssueRepository
4. Atualizar comando `status` no CLI para mostrar contagem de issues por severidade
5. Atualizar comando `crawl` para rodar o SEOAnalyzer automaticamente ao final

6. tests/unit/test_seo_analyzer.py:
   - Teste de cada tipo de issue individualmente
   - Use banco SQLite em memória com dados de fixture
   - Confirme que issues corretos são gerados com severidade correta

Restrições:
- Analyzer lê do banco — não recebe HTML diretamente
- Não implemente relatórios
- Não implemente lógica de sitemap (prepare apenas o tipo de Issue)

Ao finalizar:
1. Liste arquivos criados e alterados
2. Mostre: python main.py status <crawl_id> com saída de issues por severidade
3. Mostre: pytest tests/ -v --cov=app/analyzer
4. Liste todos os tipos de Issue implementados com descrições e severidades

Pare após concluir. Não implemente a Fase 5.
```

---

## Prompt — Fase 5: Links e Imagens

```
Leia o arquivo PLANEJAMENTO_SEO_SPIDER.md.
Use Docker para validar. Não dependa do Python instalado no Windows.

Execute exclusivamente a FASE 5.

Aprimore a análise de links e imagens.

Tarefas obrigatórias:

1. Calcular e salvar inlinks_count para cada Page:
   - Após o crawl, para cada URL rastreada, contar quantas outras páginas internas linkam para ela
   - Salvar no campo inlinks_count da tabela Page

2. Calcular e salvar outlinks_count para cada Page (links externos + internos saindo da página)

3. Calcular e salvar crawl_depth para cada Page (0 = URL inicial, 1 = linkada diretamente, etc.)

4. Adicionar ao SEOAnalyzer os seguintes Issues:

   warning:
   - orphan_page: página rastreada com inlinks_count = 0 (exceto a URL inicial)
   - broken_internal_link: link interno com status 4xx
   - broken_external_link: link externo com status 4xx (verificar apenas os externos encontrados)
   - anchor_text_empty: link interno sem texto âncora

   info:
   - image_missing_alt: (já existe — confirmar que está funcionando com dados reais)
   - high_crawl_depth: página com crawl_depth > 5

5. Adicionar ao comando `status` no CLI a exibição de:
   - Total de links internos e externos
   - Total de imagens sem alt
   - Página mais profunda (maior crawl_depth)

6. tests/unit/test_link_analysis.py — testes com grafos de links simulados no banco em memória
7. tests/unit/test_image_analysis.py

Restrições:
- Não implemente sitemaps (Fase 6)
- Não implemente relatórios (Fase 7)
- A verificação de links externos pode ser feita com um fetch HEAD simples (não crawl completo)

Ao finalizar:
1. Liste arquivos criados e alterados
2. Mostre saída do comando `status` atualizado
3. Mostre: pytest tests/ -v --cov=app

Pare após concluir. Não implemente a Fase 6.
```

---

## Prompt — Fase 6: Sitemaps

```
Leia o arquivo PLANEJAMENTO_SEO_SPIDER.md.
Use Docker para validar. Não dependa do Python instalado no Windows.

Execute exclusivamente a FASE 6.

Implemente leitura e análise de sitemaps.

Tarefas obrigatórias:

1. app/crawler/sitemap.py — Classe SitemapReader:
   - Método async read(url) → list[dict]: cada item com url, lastmod, changefreq, priority
   - Suporte a sitemap_index.xml (recursivo, máx. 5 níveis)
   - Suporte a sitemap comprimido .xml.gz
   - Suporte a sitemap_news.xml com campos extras: news:title, news:publication_date, news:publication_name
   - Busca automática em /sitemap.xml e /sitemap_index.xml se não especificado

2. Adicionar coluna sitemap_url (Boolean) na tabela Page: True se a URL aparece em algum sitemap

3. Adicionar ao SEOAnalyzer:

   warning:
   - url_in_sitemap_not_crawled: URL no sitemap mas não encontrada no crawl (pode ser bloqueada por robots ou muito profunda)
   - url_not_in_sitemap: URL rastreada mas ausente do sitemap (e indexável)
   - orphan_page_confirmed: página sem inlinks E sem sitemap

   critical:
   - noindex_in_sitemap: página com meta robots noindex mas presente no sitemap

4. Adicionar ao comando `crawl` a opção --sitemap <url> para forçar leitura de um sitemap específico
5. Adicionar ao comando `status` a contagem: URLs no sitemap / URLs rastreadas / URLs no sitemap não rastreadas

6. tests/unit/test_sitemap_reader.py com fixtures XML em tests/fixtures/sitemap_*.xml:
   - sitemap_simple.xml
   - sitemap_index.xml
   - sitemap_news.xml
   - sitemap_gz.xml.gz

Restrições:
- Não implemente relatórios Excel (Fase 7)
- Não implemente relatório executivo (Fase 8)

Ao finalizar:
1. Liste arquivos criados e alterados
2. Mostre exemplo de saída do comando `crawl` com --sitemap
3. Mostre: pytest tests/ -v --cov=app/crawler/sitemap
4. Mostre contagem de Issues novos gerados com sitemap real

Pare após concluir. Não implemente a Fase 7.
```

---

## Prompt — Fase 7: Relatórios Excel

```
Leia o arquivo PLANEJAMENTO_SEO_SPIDER.md.
Use Docker para validar. Não dependa do Python instalado no Windows.

Execute exclusivamente a FASE 7.

Implemente exportação Excel em app/reports/excel_report.py.

Tarefas obrigatórias:

Criar classe ExcelReport com método generate(crawl_id, output_path) → Path que produz arquivo .xlsx com as seguintes abas:

1. Overview:
   - Score geral (0-100, calculado como: 100 - (critical*10 + warning*3 + info*1), mínimo 0)
   - Total URLs rastreadas, indexáveis, não-indexáveis
   - Contagem de issues por severidade
   - Top 5 tipos de issue mais frequentes
   - Data do crawl e duração

2. URLs: todas as Pages com colunas: URL, Status HTTP, Title, Title Length, Meta Description, Meta Desc Length, H1, Canonical, Meta Robots, Indexable, Crawl Depth, Inlinks, Outlinks, Response Time (ms), Size (KB)

3. Issues: todos os Issues com colunas: URL, Tipo, Severidade, Descrição

4. Titles: URL, Title, Length, Duplicate (Yes/No), Issue

5. Descriptions: URL, Description, Length, Duplicate (Yes/No), Issue

6. H1: URL, H1, H1 Count, Issue

7. Canonicals: URL, Canonical Declared, Match (Yes/No/Missing), Issue

8. Links: Source URL, Target URL, Anchor Text, Rel, Is Internal, Target Status

9. Images: Page URL, Image Src, Alt, Missing Alt, Width, Height

10. Sitemap: URL, In Sitemap (Yes/No), In Crawl (Yes/No), Status HTTP, Indexable

Formatação obrigatória:
- Linha de cabeçalho com fundo azul escuro (#1F3864) e texto branco, negrito
- Linhas de issues críticos: fundo vermelho claro (#FFCCCC)
- Linhas de issues warning: fundo amarelo claro (#FFF2CC)
- Linhas de issues info: fundo azul claro (#DEEAF1)
- Auto-filter em todas as abas
- Freeze na primeira linha (cabeçalhos fixos)
- Largura de colunas automática (ajustada ao conteúdo, máx. 60 chars)

5. Integrar ao comando CLI: python main.py report <crawl_id> --format excel --output exports/

6. tests/unit/test_excel_report.py:
   - Testar geração com dados de fixture
   - Verificar que todas as abas existem
   - Verificar que contagens estão corretas
   - Usar openpyxl para ler e validar o arquivo gerado

Restrições:
- Não implemente relatório executivo Markdown/HTML (Fase 8)
- Use somente openpyxl (não xlsxwriter, não pandas)
- O arquivo deve abrir sem erros no Excel e no Google Sheets

Ao finalizar:
1. Liste arquivos criados e alterados
2. Mostre: python main.py report <crawl_id> --format excel
3. Liste as abas geradas com contagem de linhas em cada uma
4. Mostre: pytest tests/ -v --cov=app/reports

Pare após concluir. Não implemente a Fase 8.
```

---

## Prompt — Fase 8: Relatório Executivo

```
Leia o arquivo PLANEJAMENTO_SEO_SPIDER.md.
Use Docker para validar. Não dependa do Python instalado no Windows.

Execute exclusivamente a FASE 8.

Implemente relatório executivo em app/reports/executive_report.py.

Tarefas obrigatórias:

1. Classe ExecutiveReport com método generate(crawl_id, output_path, format) → Path
   Suporte a format: "markdown" | "html"

2. Conteúdo obrigatório do relatório:
   a. Cabeçalho: URL do site, data do crawl, duração, total de páginas
   b. Score SEO Geral (0-100) com classificação: Excelente (90+), Bom (70-89), Regular (50-69), Crítico (<50)
   c. Score por categoria: Titles, Descriptions, H1, Canonicals, Links, Imagens, Velocidade
   d. Resumo Executivo: 3-5 frases descrevendo o estado geral do site
   e. Top 10 Problemas Críticos: tipo, descrição, URLs afetadas (máx. 5 URLs por problema), impacto esperado
   f. Problemas por categoria com contagem e % de páginas afetadas
   g. Recomendações priorizadas (critical primeiro, depois warning)
   h. Se crawl anterior existir: comparação delta (issues resolvidos, issues novos, score anterior vs atual)

3. Template Jinja2 para HTML em app/reports/templates/executive_report.html:
   - Design limpo com CSS inline (sem dependências externas)
   - Cores semânticas: vermelho para critical, amarelo para warning, azul para info, verde para bom
   - Tabelas responsivas
   - Indicador visual do score (barra de progresso em CSS puro)

4. Integrar ao CLI: python main.py report <crawl_id> --format markdown e --format html

5. tests/unit/test_executive_report.py:
   - Testar geração Markdown com dados de fixture
   - Testar geração HTML com dados de fixture
   - Verificar presença dos elementos obrigatórios no output
   - Testar cálculo de score por categoria

Ao finalizar:
1. Mostre 20 primeiras linhas do Markdown gerado para um crawl de exemplo
2. Mostre: pytest tests/ -v --cov=app/reports
3. Confirme que o HTML abre corretamente em navegador

Pare após concluir. Não implemente a Fase 9.
```

---

## Prompt — Fase 9: Google News e Discover

```
Leia o arquivo PLANEJAMENTO_SEO_SPIDER.md.
Use Docker para validar. Não dependa do Python instalado no Windows.

Execute exclusivamente a FASE 9.

Implemente análise para portais de notícias.

Tarefas obrigatórias:

1. app/parser/schema_parser.py — Classe SchemaParser com método parse(html) → list[dict]:
   - Extrair todos os blocos JSON-LD da página
   - Para cada bloco com @type: retornar tipo, campos encontrados e campos ausentes
   - Validar NewsArticle: campos obrigatórios para Google News: headline, datePublished, dateModified, author.name, publisher.name, publisher.logo, image

2. app/analyzer/news_analyzer.py — Classe NewsAnalyzer com método analyze(crawl_id) → list[Issue]:

   Para cada página indexável com conteúdo HTML:

   critical:
   - news_missing_schema: página sem nenhum JSON-LD
   - news_missing_date_published: NewsArticle sem datePublished
   - news_date_format_invalid: datePublished não está em formato ISO 8601
   - news_missing_author: NewsArticle sem author.name
   - news_missing_publisher: NewsArticle sem publisher.name
   - news_sitemap_missing_date: URL no sitemap_news.xml sem news:publication_date

   warning:
   - news_missing_image: NewsArticle sem campo image
   - news_image_too_small: imagem principal < 1200px de largura (sinal para Discover)
   - news_title_too_long: headline > 110 caracteres
   - news_date_modified_missing: NewsArticle sem dateModified
   - discover_missing_large_image: nenhuma imagem >= 1200px na página (sinal Discover)

   info:
   - news_missing_og_article: página de artigo sem og:type = "article"
   - news_publisher_center_logo: publisher.logo ausente ou com dimensões incorretas (60x600px recomendado)

3. Adicionar ao ExcelReport e ExecutiveReport uma aba/seção "Google News":
   - Por URL: schema encontrado, campos ausentes, data publicação, autor, publisher, score News

4. Adicionar ao CLI: python main.py crawl <url> --news para ativar análise de notícias

5. tests/unit/test_schema_parser.py com fixtures HTML contendo:
   - JSON-LD NewsArticle completo
   - JSON-LD incompleto (sem author)
   - Múltiplos JSON-LD na mesma página
   - Página sem JSON-LD

6. tests/unit/test_news_analyzer.py

Restrições:
- Não implemente integração com Publisher Center API (futuro)
- Não implemente Playwright/JS rendering (futuro)

Ao finalizar:
1. Liste todos os tipos de Issues de notícias implementados
2. Mostre exemplo de saída para uma página de portal de notícias real
3. Mostre: pytest tests/ -v --cov=app/analyzer/news_analyzer

Pare após concluir. Não implemente a Fase 10.
```

---

## Prompt — Fase 10: Preparação SaaS

```
Leia o arquivo PLANEJAMENTO_SEO_SPIDER.md.
Use Docker para validar. Não dependa do Python instalado no Windows.

Execute exclusivamente a FASE 10.

Prepare o projeto para operação como SaaS.

Tarefas obrigatórias:

1. API REST com FastAPI em app/api/:
   - app/api/main.py: configuração FastAPI com CORS, autenticação por API Key (header X-API-Key)
   - app/api/routes/crawls.py:
     POST /crawls — iniciar novo crawl (body: url, config opcional)
     GET /crawls/{crawl_id} — status e métricas do crawl
     GET /crawls/{crawl_id}/pages — lista paginada de páginas
     GET /crawls/{crawl_id}/issues — lista paginada de issues filtráveis por severidade
     GET /crawls/{crawl_id}/report — gerar e baixar relatório (query param: format=excel|html|markdown)
     GET /crawls — histórico de crawls do usuário
   - app/api/schemas.py: Pydantic models para request/response
   - Autenticação simples: API Key em .env, validada em todas as rotas

2. Suporte a PostgreSQL:
   - DATABASE_URL já suportada via pydantic-settings
   - Testar que models e repositories funcionam com PostgreSQL (use psycopg2-binary no requirements)
   - Documentar no README como trocar de SQLite para PostgreSQL

3. Docker:
   - Dockerfile multi-stage: base Python 3.11-slim, instalar deps, copiar app
   - docker-compose.yml: serviço app + serviço postgres (com volume) + healthcheck
   - .env.docker.example com variáveis para ambiente Docker

4. Histórico e comparação:
   - Endpoint GET /crawls/{crawl_id}/compare/{other_crawl_id} — retorna delta de issues (resolvidos, novos, mantidos)
   - Adicionar ao ExecutiveReport a seção de comparação quando dois crawl_ids forem fornecidos

5. Documentação:
   - README.md: seção completa de Deploy com Docker
   - README.md: seção de API com exemplos de curl para cada endpoint
   - Swagger automático via FastAPI em /docs

6. tests/integration/test_api.py — testes dos endpoints com TestClient do FastAPI e banco em memória

Restrições:
- Não implemente frontend web (futuro)
- Não implemente autenticação OAuth/JWT (API Key é suficiente para MVP SaaS)
- Não implemente billing/planos

Ao finalizar:
1. Mostre: docker-compose up e os endpoints disponíveis
2. Mostre: curl -H "X-API-Key: sua-key" http://localhost:8000/crawls
3. Mostre: pytest tests/ -v --cov=app
4. Confirme que o Swagger em /docs está funcionando

Pare após concluir.
```

---

## Notas de Uso

**Onde colar os prompts:** Cole cada prompt diretamente em uma nova conversa com o Codex. Nunca continue na mesma conversa da fase anterior.

**Se o Codex pular etapas:** Adicione ao início do prompt: "ATENÇÃO: Execute APENAS o que está descrito. Não antecipe fases futuras."

**Se um teste falhar:** Peça ao Codex para corrigir antes de avançar: "O teste X está falhando com o erro Y. Corrija sem implementar nada além do necessário."

**Aprovação de fase:** Só passe para o próximo prompt quando `pytest tests/ -v` retornar 0 falhas.
