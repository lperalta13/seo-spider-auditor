from __future__ import annotations

from app.analyzer.seo_analyzer import SEOAnalyzer
from app.storage.database import get_engine, get_session, init_db
from app.storage.models import Base, CrawlStatus, IssueSeverity
from app.storage.repositories import CrawlRepository, ImageRepository, IssueRepository, PageRepository

DATABASE_URL = "sqlite+pysqlite:///:memory:"


def setup_function() -> None:
    init_db(DATABASE_URL)
    Base.metadata.drop_all(bind=get_engine(DATABASE_URL))
    Base.metadata.create_all(bind=get_engine(DATABASE_URL))


def test_image_analysis_flags_missing_alt_with_real_image_rows() -> None:
    crawl_id = _create_crawl()
    with get_session(DATABASE_URL) as session:
        page = PageRepository(session).create(**_page_data("https://example.com/gallery", crawl_id))
        ImageRepository(session).bulk_create(
            [
                {
                    "page_id": page.id,
                    "src": "https://example.com/hero.jpg",
                    "alt": None,
                    "title": "Hero",
                    "width": 1200,
                    "height": 630,
                    "missing_alt": True,
                },
                {
                    "page_id": page.id,
                    "src": "https://example.com/thumb.jpg",
                    "alt": "Thumbnail",
                    "title": None,
                    "width": 300,
                    "height": 200,
                    "missing_alt": False,
                },
            ]
        )

    issues = SEOAnalyzer(DATABASE_URL, external_status_checker=_external_ok).analyze(crawl_id)

    image_issue = next(issue for issue in issues if issue.tipo == "image_missing_alt")
    assert image_issue.severidade == IssueSeverity.INFO
    assert "1 imagem(ns) sem alt" in image_issue.descricao

    with get_session(DATABASE_URL) as session:
        persisted = IssueRepository(session).get_by_crawl_id(crawl_id)

    assert len(persisted) == len(issues)


async def _external_ok(_: str) -> int | None:
    return 200


def _create_crawl() -> int:
    with get_session(DATABASE_URL) as session:
        crawl = CrawlRepository(session).create(
            url_base="https://example.com",
            status=CrawlStatus.DONE,
            total_urls=1,
            config_json="{}",
        )
        return crawl.id


def _page_data(url: str, crawl_id: int) -> dict:
    return {
        "crawl_id": crawl_id,
        "url": url,
        "url_canonica": url,
        "status_http": 200,
        "redirect_url": None,
        "content_type": "text/html",
        "title": "Valid SEO Title With Enough Length",
        "title_length": 32,
        "meta_description": "D" * 80,
        "meta_description_length": 80,
        "h1": "Heading",
        "h1_count": 1,
        "h2_count": 0,
        "canonical_tag": url,
        "meta_robots": "index, follow",
        "indexable": True,
        "crawl_depth": 1,
        "response_time_ms": 120,
        "size_bytes": 1024,
        "inlinks_count": 1,
        "outlinks_count": 0,
        "has_schema_org": False,
    }
