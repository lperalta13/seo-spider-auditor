# SEO Spider Pro — Planejamento Mestre v2

---

## Visão Geral

SEO Spider Pro é uma ferramenta profissional de auditoria SEO técnica desenvolvida em Python, com foco inicial em portais de notícias, blogs, sites institucionais e e-commerces.

Objetivo: oferecer funcionalidades equivalentes ao Screaming Frog SEO Spider, com arquitetura preparada para evolução a SaaS.

---

## Stack Tecnológica

| Camada | Tecnologia |
|---|---|
| Linguagem | Python 3.11+ |
| CLI | Typer + Rich |
| Crawler | aiohttp + asyncio |
| Parser HTML | BeautifulSoup4 + lxml |
| Banco de dados | SQLite (MVP) → PostgreSQL (SaaS) |
| ORM / Migrations | SQLAlchemy + Alembic |
| Relatórios | openpyxl + Jinja2 |
| Testes | pytest + pytest-asyncio |
| Logging | structlog |
| Config | pydantic-settings + .env |
| Linting / Format | ruff + black |

---

## Arquitetura de Diretórios

```
seo_spider_pro/
├── app/
│   ├── crawler/          # Fase 1 — Descoberta e rastreamento de URLs
│   │   ├── __init__.py
│   │   ├── engine.py       # Orquestrador assíncrono
│   │   ├── fetcher.py      # HTTP requests com aiohttp
│   │   ├── url_utils.py    # Normalização e validação de URLs
│   │   └── robots.py       # Leitura e respeito ao robots.txt
│   │
│   ├── parser/           # Fase 3 — Extração de dados SEO do HTML
│   │   ├── __init__.py
│   │   ├── seo_parser.py   # Title, meta, canonical, h1, h2, robots
│   │   ├── link_parser.py  # Inlinks, outlinks, âncoras
│   │   └── image_parser.py # Imagens e atributos alt
│   │
│   ├── analyzer/         # Fase 4 — Regras e detecção de problemas
│   │   ├── __init__.py
│   │   ├── seo_analyzer.py # Duplicatas, ausências, violações
│   │   └── rules.py        # Regras configuráveis de auditoria
│   │
│   ├── storage/          # Fase 2 — Persistência
│   │   ├── __init__.py
│   │   ├── database.py     # Configuração SQLAlchemy
│   │   ├── models.py       # Modelos de dados
│   │   └── repositories.py # Acesso a dados (padrão Repository)
│   │
│   ├── reports/          # Fases 7 e 8 — Exportação
│   │   ├── __init__.py
│   │   ├── excel_report.py
│   │   └── executive_report.py
│   │
│   └── cli/              # Interface de linha de comando
│       ├── __init__.py
│       └── commands.py
│
├── data/                 # Banco de dados local e arquivos temporários
├── exports/              # Relatórios gerados
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
│
├── main.py
├── .env.example
├── .gitignore
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

---

## Modelos de Dados

### `Crawl` (sessão de rastreamento)
```
id, url_base, status, total_urls, created_at, finished_at, config_json
```

### `Page` (cada URL rastreada)
```
id, crawl_id, url, url_canonica, status_http, content_type,
title, title_length, meta_description, meta_description_length,
h1, h1_count, h2_count, canonical_tag, meta_robots,
indexable, crawl_depth, response_time_ms, size_bytes,
inlinks_count, outlinks_count, has_schema_org,
created_at
```

### `Issue` (problemas detectados)
```
id, page_id, crawl_id, tipo, severidade, descricao, created_at
```

### `Link`
```
id, crawl_id, source_url, target_url, anchor_text, rel, is_internal
```

### `Image`
```
id, page_id, src, alt, title, width, height, missing_alt
```

---

## Requisitos Não Funcionais

### Performance
- Suporte a 10.000+ URLs por sessão
- Crawl assíncrono com concorrência configurável (padrão: 10 workers)
- Delay entre requests configurável para respeitar servidores
- Timeout por request configurável
- Baixo consumo de memória (streaming, sem carregar tudo em RAM)

### Confiabilidade
- Retentativa automática em falhas de rede (3 tentativas)
- Respeito ao robots.txt
- User-Agent configurável e identificável
- Tratamento de redirecionamentos (até 5 saltos)

### Qualidade de Código
- Cobertura de testes mínima: 80%
- Funções com no máximo 50 linhas
- Classes com responsabilidade única
- Logs estruturados em JSON com structlog
- Nenhum print() no código de produção

---

## Configuração via .env

```env
# Crawl
MAX_CONCURRENT_REQUESTS=10
REQUEST_DELAY_MS=200
REQUEST_TIMEOUT_S=30
MAX_RETRIES=3
MAX_DEPTH=10
MAX_URLS=10000
USER_AGENT="SEOSpiderPro/1.0 (+https://github.com/seu-repo)"

# Banco
DATABASE_URL=sqlite:///data/seo_spider.db

# Logs
LOG_LEVEL=INFO
LOG_FORMAT=json
```

---

## Roadmap de Fases

### Fase 0 — Estrutura Inicial
**Entregáveis:**
- Estrutura de diretórios completa
- `requirements.txt` e `requirements-dev.txt`
- `.env.example`
- `.gitignore`
- `main.py` com CLI via Typer
- Comandos CLI: `crawl`, `report`, `status`, `version`
- `README.md` com instruções de uso
- Testes da CLI

---

### Fase 1 — Crawler Assíncrono
**Entregáveis:**
- `fetcher.py`: HTTP requests com aiohttp, headers, timeout, retry
- `url_utils.py`: normalização, validação, deduplicação de URLs
- `robots.py`: leitura e cache do robots.txt
- `engine.py`: orquestrador com fila assíncrona, controle de profundidade, concorrência
- Output temporário em memória (lista de dicts com url, status, response_time)
- Testes com servidor HTTP mock

---

### Fase 2 — Persistência SQLite
**Entregáveis:**
- `database.py`: engine SQLAlchemy, session factory, migrations com Alembic
- `models.py`: Crawl, Page, Issue, Link, Image
- `repositories.py`: CRUD para cada modelo
- Script de migração inicial
- Integração com o crawler (salvar resultados)
- Testes de repositório com banco em memória

---

### Fase 3 — Parser SEO
**Entregáveis:**
- `seo_parser.py`: extração de title, meta description, canonical, h1, h2, meta robots, lang
- `link_parser.py`: extração de todos os links internos e externos com âncoras e atributos rel
- `image_parser.py`: extração de imagens com src, alt, title, dimensões
- Integração com a pipeline do crawler
- Testes com HTML fixtures reais

---

### Fase 4 — Analisador SEO
**Entregáveis:**
- `rules.py`: definição de regras configuráveis (limites de title, description etc.)
- `seo_analyzer.py`: detecção de:
  - Title ausente, duplicado, curto (<30) ou longo (>60)
  - Meta description ausente, duplicada, curta (<70) ou longa (>160)
  - H1 ausente ou múltiplo
  - Canonical ausente ou apontando para outra URL
  - Página não-indexável (noindex, nofollow)
  - Status HTTP 4xx e 5xx
  - Redirecionamentos em cadeia
- Geração de Issues com severidade (critical, warning, info)
- Testes por tipo de problema

---

### Fase 5 — Links e Imagens
**Entregáveis:**
- Rastreamento de inlinks por URL (quantas páginas apontam para ela)
- Rastreamento de outlinks por URL
- Crawl depth calculado e armazenado
- Detecção de imagens sem atributo alt
- Detecção de links com texto âncora vazio
- Detecção de links externos quebrados (status 4xx)
- Testes com grafos de links simulados

---

### Fase 6 — Sitemaps
**Entregáveis:**
- Leitura de `sitemap.xml` e `sitemap_index.xml`
- Suporte a sitemap comprimido (.xml.gz)
- Suporte a `sitemap_news.xml` (Google News)
- Cruzamento de URLs do sitemap vs URLs rastreadas
- Detecção de URLs órfãs (no sitemap mas não linkadas internamente)
- Detecção de URLs ausentes do sitemap
- Testes com fixtures de sitemaps reais

---

### Fase 7 — Relatórios Excel
**Entregáveis (abas do arquivo .xlsx):**
- `Overview`: totais, score geral, resumo de issues por severidade
- `URLs`: todas as páginas com todos os campos
- `Issues`: todos os problemas com URL, tipo, severidade, descrição
- `Titles`: análise de titles com flags de duplicatas e alertas de tamanho
- `Descriptions`: idem para meta descriptions
- `H1`: análise de H1 com flags de ausência/duplicata
- `Canonicals`: mapeamento canonical declarado vs URL real
- `Links`: tabela de todos os links com fonte, destino, âncora
- `Images`: tabela de imagens com flags de alt ausente
- `Sitemap`: URLs do sitemap vs status de rastreamento
- Formatação profissional com cores por severidade

---

### Fase 8 — Relatório Executivo
**Entregáveis:**
- Relatório em Markdown com score, top issues, recomendações
- Exportação para HTML (template Jinja2)
- Score SEO calculado por categoria (0-100)
- Top 10 problemas críticos com URLs afetadas
- Comparação entre crawls (delta de issues)

---

### Fase 9 — Google News e Discover
**Entregáveis:**
- Detecção e validação de Schema.org `NewsArticle`
- Extração de `author`, `publisher`, `datePublished`, `dateModified`
- Validação do `sitemap_news.xml`: tags `<news:news>`, `<news:publication_date>`, `<news:title>`
- Análise de sinais para Google Discover: imagem >1200px, freshness, title não-clickbait
- Relatório específico para portais de notícias

---

### Fase 10 — Preparação SaaS
**Entregáveis:**
- Desacoplamento total dos serviços (sem imports cruzados entre módulos)
- API REST com FastAPI (endpoints: iniciar crawl, status, resultados, relatórios)
- Suporte a PostgreSQL via variável `DATABASE_URL`
- Histórico de crawls com comparação entre sessões
- Autenticação básica (API Key)
- Docker + docker-compose

---

## Funcionalidades Futuras (Pós-SaaS)

- Renderização JavaScript via Playwright
- Integração GSC (Google Search Console)
- Integração GA4
- Integração PageSpeed Insights
- Integração Ahrefs / Semrush
- IA para priorização e recomendações automáticas
- Publisher Center Analyzer
- Interface gráfica web (Next.js)

---

## Regras Arquiteturais (Invioláveis)

1. Crawler não importa Parser. Parser não importa Analyzer.
2. Cada módulo tem uma única responsabilidade.
3. Toda função nova tem teste correspondente.
4. Nenhuma função ultrapassa 50 linhas.
5. Nenhuma classe ultrapassa 200 linhas.
6. Nenhum `print()` em código de produção — usar structlog.
7. Erros nunca são silenciados sem log.
8. Configurações nunca são hardcoded — sempre via `.env`.
9. Interface gráfica somente após MVP local validado.
10. SaaS somente após todas as fases do MVP concluídas e testadas.
