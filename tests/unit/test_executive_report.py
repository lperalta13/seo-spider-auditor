from datetime import datetime, timedelta

from app.reports.executive_report import ExecutiveReport, calculate_category_scores
from app.storage.database import get_engine, get_session, init_db
from app.storage.models import Base, CrawlStatus, IssueSeverity
from app.storage.repositories import CrawlRepository, IssueRepository, PageRepository

DATABASE_URL = "sqlite+pysqlite:///:memory:"


def setup_function() -> None:
    init_db(DATABASE_URL)
    Base.metadata.drop_all(bind=get_engine(DATABASE_URL))
    Base.metadata.create_all(bind=get_engine(DATABASE_URL))


def test_generate_markdown_contains_required_sections(tmp_path) -> None:
    crawl_id = _seed_executive_fixture()

    report_file = ExecutiveReport(DATABASE_URL).generate(
        crawl_id,
        tmp_path / "exports",
        "markdown",
    )
    content = report_file.read_text(encoding="utf-8")

    assert report_file.suffix == ".md"
    assert "# Relatorio Executivo SEO - Crawl" in content
    assert "## Cabecalho" in content
    assert "## Score SEO Geral" in content
    assert "## Score por Categoria" in content
    assert "## Resumo Executivo" in content
    assert "## Google News" in content
    assert "## Top 10 Problemas Criticos" in content
    assert "## Problemas por Categoria" in content
    assert "## Recomendacoes Priorizadas" in content
    assert "## Comparacao com Crawl Anterior" in content
    assert "Score anterior vs atual: 78 -> 52" in content
    assert "Issues resolvidos: 0" in content
    assert "Issues novos: 7" in content
    assert "| Titles | 0 | Critico |" in content
    assert "| Canonicals | 33 | Critico |" in content
    assert "| Velocidade | 67 | Regular |" in content


def test_generate_html_contains_required_elements(tmp_path) -> None:
    crawl_id = _seed_executive_fixture()

    report_file = ExecutiveReport(DATABASE_URL).generate(
        crawl_id,
        tmp_path / "exports",
        "html",
    )
    content = report_file.read_text(encoding="utf-8")

    assert report_file.suffix == ".html"
    assert "<!DOCTYPE html>" in content
    assert "Relatorio Executivo SEO" in content
    assert "Score SEO Geral" in content
    assert "Google News" in content
    assert "Top 10 Problemas Criticos" in content
    assert "Recomendacoes Priorizadas" in content
    assert "width: 52%;" in content
    assert "class=\"pill critical\"" in content
    assert "Score anterior vs atual" in content


def test_calculate_category_scores_returns_expected_values() -> None:
    crawl_id = _seed_executive_fixture()
    with get_session(DATABASE_URL) as session:
        pages = PageRepository(session).get_by_crawl_id(crawl_id)
        issues = IssueRepository(session).get_by_crawl_id(crawl_id)

    scores = {item["name"]: item["score"] for item in calculate_category_scores(pages, issues)}

    assert scores == {
        "Titles": 0,
        "Descriptions": 67,
        "H1": 33,
        "Canonicals": 33,
        "Links": 100,
        "Imagens": 67,
        "Velocidade": 67,
    }


def _seed_executive_fixture() -> int:
    with get_session(DATABASE_URL) as session:
        previous = CrawlRepository(session).create(
            url_base="https://example.com",
            status=CrawlStatus.DONE,
            total_urls=3,
            config_json="{}",
        )
        previous.created_at = datetime(2026, 6, 6, 9, 0, 0)
        previous.finished_at = previous.created_at + timedelta(minutes=3)
        _seed_pages_and_issues(session, previous.id, include_current_issues=False)

        current = CrawlRepository(session).create(
            url_base="https://example.com",
            status=CrawlStatus.DONE,
            total_urls=3,
            config_json="{}",
        )
        current.created_at = datetime(2026, 6, 7, 10, 0, 0)
        current.finished_at = current.created_at + timedelta(minutes=4, seconds=12)
        _seed_pages_and_issues(session, current.id, include_current_issues=True)
        return current.id


def _seed_pages_and_issues(session, crawl_id: int, include_current_issues: bool) -> None:
    home = PageRepository(session).create(
        crawl_id=crawl_id,
        url="https://example.com/",
        status_http=200,
        title="Home",
        title_length=20,
        meta_description="Descricao principal com tamanho adequado para a home page.",
        meta_description_length=72,
        h1="Home",
        h1_count=1,
        canonical_tag="https://example.com/",
        meta_robots="index,follow",
        indexable=True,
        crawl_depth=0,
        inlinks_count=0,
        outlinks_count=2,
        response_time_ms=350,
        size_bytes=4096,
    )
    category = PageRepository(session).create(
        crawl_id=crawl_id,
        url="https://example.com/category",
        status_http=200,
        title="Categoria compartilhada",
        title_length=55,
        meta_description="Descricao compartilhada entre paginas para simular duplicidade aceitavel.",
        meta_description_length=75,
        h1="Categoria",
        h1_count=2 if include_current_issues else 1,
        canonical_tag=(
            "https://example.com/categoria-canonica"
            if include_current_issues
            else "https://example.com/category"
        ),
        meta_robots="index,follow",
        indexable=True,
        crawl_depth=2,
        inlinks_count=1,
        outlinks_count=3,
        response_time_ms=900,
        size_bytes=2048,
    )
    product = PageRepository(session).create(
        crawl_id=crawl_id,
        url="https://example.com/product",
        status_http=404 if include_current_issues else 200,
        title="Categoria compartilhada",
        title_length=55,
        meta_description=(
            None
            if include_current_issues
            else "Descricao de produto com tamanho suficiente para aparecer muito bem."
        ),
        meta_description_length=0 if include_current_issues else 72,
        h1=None if include_current_issues else "Produto",
        h1_count=0 if include_current_issues else 1,
        canonical_tag=None if include_current_issues else "https://example.com/product",
        meta_robots="index,follow",
        indexable=True,
        crawl_depth=6,
        inlinks_count=1,
        outlinks_count=0,
        response_time_ms=1100,
        size_bytes=1024,
    )

    issues = [
        {
            "page_id": home.id,
            "crawl_id": crawl_id,
            "tipo": "title_too_short",
            "severidade": IssueSeverity.WARNING,
            "descricao": "Title abaixo do limite minimo configurado. Title com 20 caracteres; minimo 30.",
        },
        {
            "page_id": category.id,
            "crawl_id": crawl_id,
            "tipo": "title_duplicate",
            "severidade": IssueSeverity.WARNING,
            "descricao": "Title duplicado em duas ou mais paginas. Title duplicado: Categoria compartilhada",
        },
        {
            "page_id": product.id,
            "crawl_id": crawl_id,
            "tipo": "title_duplicate",
            "severidade": IssueSeverity.WARNING,
            "descricao": "Title duplicado em duas ou mais paginas. Title duplicado: Categoria compartilhada",
        },
    ]

    if include_current_issues:
        issues.extend(
            [
                {
                    "page_id": product.id,
                    "crawl_id": crawl_id,
                    "tipo": "status_4xx",
                    "severidade": IssueSeverity.CRITICAL,
                    "descricao": "Pagina retornou status HTTP 4xx. Status HTTP 404.",
                },
                {
                    "page_id": product.id,
                    "crawl_id": crawl_id,
                    "tipo": "h1_missing",
                    "severidade": IssueSeverity.CRITICAL,
                    "descricao": "Pagina sem H1. H1 ausente.",
                },
                {
                    "page_id": category.id,
                    "crawl_id": crawl_id,
                    "tipo": "h1_multiple",
                    "severidade": IssueSeverity.WARNING,
                    "descricao": "Pagina com mais de um H1. Pagina possui 2 H1.",
                },
                {
                    "page_id": product.id,
                    "crawl_id": crawl_id,
                    "tipo": "canonical_missing",
                    "severidade": IssueSeverity.WARNING,
                    "descricao": "Pagina sem canonical. Canonical ausente.",
                },
                {
                    "page_id": category.id,
                    "crawl_id": crawl_id,
                    "tipo": "canonical_self_referencing_wrong",
                    "severidade": IssueSeverity.CRITICAL,
                    "descricao": "Canonical aponta para URL diferente da propria pagina. Canonical aponta para https://example.com/categoria-canonica.",
                },
                {
                    "page_id": product.id,
                    "crawl_id": crawl_id,
                    "tipo": "description_missing",
                    "severidade": IssueSeverity.WARNING,
                    "descricao": "Pagina sem meta description. Meta description ausente.",
                },
                {
                    "page_id": product.id,
                    "crawl_id": crawl_id,
                    "tipo": "image_missing_alt",
                    "severidade": IssueSeverity.INFO,
                    "descricao": "Pagina com imagem sem atributo alt. Pagina possui 1 imagem(ns) sem alt.",
                },
                {
                    "page_id": product.id,
                    "crawl_id": crawl_id,
                    "tipo": "high_crawl_depth",
                    "severidade": IssueSeverity.INFO,
                    "descricao": "Pagina com crawl depth alto. Pagina encontrada na profundidade 6.",
                },
            ]
        )
    else:
        issues.append(
            {
                "page_id": product.id,
                "crawl_id": crawl_id,
                "tipo": "canonical_missing",
                "severidade": IssueSeverity.WARNING,
                "descricao": "Pagina sem canonical. Canonical ausente.",
            }
        )

    IssueRepository(session).bulk_create(issues)
