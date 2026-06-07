from datetime import datetime, timedelta

from openpyxl import load_workbook

from app.reports.excel_report import ExcelReport
from app.storage.database import get_engine, get_session, init_db
from app.storage.models import Base, CrawlStatus, IssueSeverity
from app.storage.repositories import (
    CrawlRepository,
    ImageRepository,
    IssueRepository,
    LinkRepository,
    PageRepository,
    SitemapRepository,
)

DATABASE_URL = "sqlite+pysqlite:///:memory:"


def setup_function() -> None:
    init_db(DATABASE_URL)
    Base.metadata.drop_all(bind=get_engine(DATABASE_URL))
    Base.metadata.create_all(bind=get_engine(DATABASE_URL))


def test_excel_report_generates_expected_workbook(tmp_path) -> None:
    crawl_id = _seed_report_fixture()
    output_path = tmp_path / "exports"

    report_file = ExcelReport(DATABASE_URL).generate(crawl_id, output_path)

    workbook = load_workbook(report_file)
    assert workbook.sheetnames == [
        "Overview",
        "URLs",
        "Issues",
        "Titles",
        "Descriptions",
        "H1",
        "Canonicals",
        "Links",
        "Images",
        "Google News",
        "Sitemap",
    ]

    assert report_file.suffix == ".xlsx"
    assert workbook["Overview"].max_row == 15
    assert workbook["URLs"].max_row == 4
    assert workbook["Issues"].max_row == 11
    assert workbook["Titles"].max_row == 4
    assert workbook["Descriptions"].max_row == 4
    assert workbook["H1"].max_row == 4
    assert workbook["Canonicals"].max_row == 4
    assert workbook["Links"].max_row == 4
    assert workbook["Images"].max_row == 3
    assert workbook["Google News"].max_row == 4
    assert workbook["Sitemap"].max_row == 5

    overview = workbook["Overview"]
    overview_values = {
        row[0]: row[1] for row in overview.iter_rows(min_row=2, values_only=True)
    }
    assert overview.freeze_panes == "A2"
    assert overview.auto_filter.ref == overview.dimensions
    assert overview["A1"].fill.fgColor.rgb.endswith("1F3864")
    assert overview_values["SEO Score"] == 53
    assert overview_values["Total URLs Crawled"] == 3
    assert overview_values["Indexable URLs"] == 2
    assert overview_values["Non-Indexable URLs"] == 1
    assert overview_values["Critical Issues"] == 3
    assert overview_values["Warning Issues"] == 5
    assert overview_values["Info Issues"] == 2
    assert overview_values["Top Issue 1: title_duplicate"] == 2

    issues_sheet = workbook["Issues"]
    first_issue = [cell.value for cell in issues_sheet[2]]
    assert first_issue == [
        "https://example.com/",
        "title_too_short",
        "warning",
        "Title abaixo do limite minimo configurado. Title com 10 caracteres; minimo 30.",
    ]
    assert issues_sheet["C2"].fill.fgColor.rgb.endswith("FFF2CC")
    assert issues_sheet["C5"].fill.fgColor.rgb.endswith("FFCCCC")

    sitemap_rows = list(workbook["Sitemap"].iter_rows(min_row=2, values_only=True))
    assert ("https://example.com/orphan", "Yes", "No", None, None) in sitemap_rows
    assert ("https://example.com/about", "No", "Yes", 200, "Yes") in sitemap_rows

    google_news_rows = list(
        workbook["Google News"].iter_rows(min_row=2, values_only=True)
    )
    assert google_news_rows[0][0] == "https://example.com/"


def _seed_report_fixture() -> int:
    with get_session(DATABASE_URL) as session:
        crawl = CrawlRepository(session).create(
            url_base="https://example.com",
            status=CrawlStatus.DONE,
            total_urls=3,
            config_json="{}",
        )
        crawl.created_at = datetime(2026, 6, 7, 10, 0, 0)
        crawl.finished_at = crawl.created_at + timedelta(minutes=5, seconds=30)

        home = PageRepository(session).create(
            crawl_id=crawl.id,
            url="https://example.com/",
            status_http=200,
            title="Home Title",
            title_length=10,
            meta_description="Descricao curta",
            meta_description_length=15,
            h1="Pagina Inicial",
            h1_count=1,
            canonical_tag="https://example.com/",
            meta_robots="index,follow",
            indexable=True,
            crawl_depth=0,
            inlinks_count=0,
            outlinks_count=2,
            response_time_ms=120.5,
            size_bytes=4096,
            sitemap_url=True,
        )
        about = PageRepository(session).create(
            crawl_id=crawl.id,
            url="https://example.com/about",
            status_http=200,
            title="Shared Title",
            title_length=55,
            meta_description="Descricao compartilhada",
            meta_description_length=90,
            h1="Sobre",
            h1_count=2,
            canonical_tag="https://example.com/canonical-about",
            meta_robots="index,follow",
            indexable=True,
            crawl_depth=2,
            inlinks_count=1,
            outlinks_count=1,
            response_time_ms=95,
            size_bytes=2048,
            sitemap_url=False,
        )
        private = PageRepository(session).create(
            crawl_id=crawl.id,
            url="https://example.com/private",
            status_http=404,
            title="Shared Title",
            title_length=55,
            meta_description="Descricao compartilhada",
            meta_description_length=90,
            h1=None,
            h1_count=0,
            canonical_tag=None,
            meta_robots="noindex,nofollow",
            indexable=False,
            crawl_depth=6,
            inlinks_count=0,
            outlinks_count=0,
            response_time_ms=220,
            size_bytes=1024,
            sitemap_url=True,
        )

        IssueRepository(session).bulk_create(
            [
                {
                    "page_id": home.id,
                    "crawl_id": crawl.id,
                    "tipo": "title_too_short",
                    "severidade": IssueSeverity.WARNING,
                    "descricao": "Title abaixo do limite minimo configurado. Title com 10 caracteres; minimo 30.",
                },
                {
                    "page_id": about.id,
                    "crawl_id": crawl.id,
                    "tipo": "title_duplicate",
                    "severidade": IssueSeverity.WARNING,
                    "descricao": "Title duplicado em duas ou mais paginas. Title duplicado: Shared Title",
                },
                {
                    "page_id": private.id,
                    "crawl_id": crawl.id,
                    "tipo": "title_duplicate",
                    "severidade": IssueSeverity.WARNING,
                    "descricao": "Title duplicado em duas ou mais paginas. Title duplicado: Shared Title",
                },
                {
                    "page_id": private.id,
                    "crawl_id": crawl.id,
                    "tipo": "status_4xx",
                    "severidade": IssueSeverity.CRITICAL,
                    "descricao": "Pagina retornou status HTTP 4xx. Status HTTP 404.",
                },
                {
                    "page_id": private.id,
                    "crawl_id": crawl.id,
                    "tipo": "h1_missing",
                    "severidade": IssueSeverity.CRITICAL,
                    "descricao": "Pagina sem H1. H1 ausente.",
                },
                {
                    "page_id": about.id,
                    "crawl_id": crawl.id,
                    "tipo": "h1_multiple",
                    "severidade": IssueSeverity.WARNING,
                    "descricao": "Pagina com mais de um H1. Pagina possui 2 H1.",
                },
                {
                    "page_id": private.id,
                    "crawl_id": crawl.id,
                    "tipo": "canonical_missing",
                    "severidade": IssueSeverity.WARNING,
                    "descricao": "Pagina sem canonical. Canonical ausente.",
                },
                {
                    "page_id": about.id,
                    "crawl_id": crawl.id,
                    "tipo": "canonical_self_referencing_wrong",
                    "severidade": IssueSeverity.CRITICAL,
                    "descricao": "Canonical aponta para URL diferente da propria pagina. Canonical aponta para https://example.com/canonical-about.",
                },
                {
                    "page_id": home.id,
                    "crawl_id": crawl.id,
                    "tipo": "image_missing_alt",
                    "severidade": IssueSeverity.INFO,
                    "descricao": "Pagina com imagem sem atributo alt. Pagina possui 1 imagem(ns) sem alt.",
                },
                {
                    "page_id": private.id,
                    "crawl_id": crawl.id,
                    "tipo": "image_missing_alt",
                    "severidade": IssueSeverity.INFO,
                    "descricao": "Pagina com imagem sem atributo alt. Pagina possui 1 imagem(ns) sem alt.",
                },
            ]
        )

        LinkRepository(session).bulk_create(
            [
                {
                    "crawl_id": crawl.id,
                    "source_url": home.url,
                    "target_url": about.url,
                    "anchor_text": "Sobre",
                    "rel": None,
                    "is_internal": True,
                },
                {
                    "crawl_id": crawl.id,
                    "source_url": home.url,
                    "target_url": private.url,
                    "anchor_text": "Privado",
                    "rel": "nofollow",
                    "is_internal": True,
                },
                {
                    "crawl_id": crawl.id,
                    "source_url": about.url,
                    "target_url": "https://external.test/page",
                    "anchor_text": "Externo",
                    "rel": "noopener",
                    "is_internal": False,
                },
            ]
        )

        ImageRepository(session).bulk_create(
            [
                {
                    "page_id": home.id,
                    "src": "https://example.com/img/home.jpg",
                    "alt": None,
                    "title": None,
                    "width": 1200,
                    "height": 630,
                    "missing_alt": True,
                },
                {
                    "page_id": private.id,
                    "src": "https://example.com/img/private.jpg",
                    "alt": "",
                    "title": None,
                    "width": 800,
                    "height": 600,
                    "missing_alt": True,
                },
            ]
        )

        SitemapRepository(session).replace_entries(
            crawl.id,
            [
                {"crawl_id": crawl.id, "page_id": home.id, "url": home.url},
                {"crawl_id": crawl.id, "page_id": private.id, "url": private.url},
                {
                    "crawl_id": crawl.id,
                    "page_id": None,
                    "url": "https://example.com/orphan",
                },
            ],
        )

        return crawl.id
