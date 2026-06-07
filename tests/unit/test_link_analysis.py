from __future__ import annotations

from app.analyzer.seo_analyzer import SEOAnalyzer
from app.storage.database import get_engine, get_session, init_db
from app.storage.models import Base, CrawlStatus, IssueSeverity
from app.storage.repositories import CrawlRepository, IssueRepository, LinkRepository, PageRepository

DATABASE_URL = "sqlite+pysqlite:///:memory:"


def setup_function() -> None:
    init_db(DATABASE_URL)
    Base.metadata.drop_all(bind=get_engine(DATABASE_URL))
    Base.metadata.create_all(bind=get_engine(DATABASE_URL))


def test_link_analysis_generates_link_graph_issues() -> None:
    crawl_id = _create_crawl()
    with get_session(DATABASE_URL) as session:
        page_repository = PageRepository(session)
        link_repository = LinkRepository(session)

        page_repository.bulk_create(
            [
                _page_data("https://example.com/", crawl_id, crawl_depth=0, inlinks_count=0),
                _page_data(
                    "https://example.com/category",
                    crawl_id,
                    crawl_depth=1,
                    inlinks_count=1,
                ),
                _page_data(
                    "https://example.com/deep",
                    crawl_id,
                    status_http=404,
                    crawl_depth=6,
                    inlinks_count=1,
                ),
                _page_data(
                    "https://example.com/orphan",
                    crawl_id,
                    crawl_depth=2,
                    inlinks_count=0,
                ),
            ]
        )
        link_repository.bulk_create(
            [
                {
                    "crawl_id": crawl_id,
                    "source_url": "https://example.com/",
                    "target_url": "https://example.com/category",
                    "anchor_text": "Categoria",
                    "rel": None,
                    "is_internal": True,
                },
                {
                    "crawl_id": crawl_id,
                    "source_url": "https://example.com/category",
                    "target_url": "https://example.com/deep",
                    "anchor_text": None,
                    "rel": None,
                    "is_internal": True,
                },
                {
                    "crawl_id": crawl_id,
                    "source_url": "https://example.com/category",
                    "target_url": "https://external.test/broken",
                    "anchor_text": "Parceiro",
                    "rel": None,
                    "is_internal": False,
                },
            ]
        )

    async def fake_external_status(url: str) -> int | None:
        assert url == "https://external.test/broken"
        return 404

    issues = SEOAnalyzer(
        DATABASE_URL,
        external_status_checker=fake_external_status,
    ).analyze(crawl_id)

    _assert_issue(issues, "anchor_text_empty", IssueSeverity.WARNING)
    _assert_issue(issues, "broken_internal_link", IssueSeverity.WARNING)
    _assert_issue(issues, "broken_external_link", IssueSeverity.WARNING)
    _assert_issue(issues, "orphan_page", IssueSeverity.WARNING)
    _assert_issue(issues, "high_crawl_depth", IssueSeverity.INFO)

    orphan_issues = [issue for issue in issues if issue.tipo == "orphan_page"]
    assert len(orphan_issues) == 1
    assert "https://example.com/" not in orphan_issues[0].descricao

    with get_session(DATABASE_URL) as session:
        persisted = IssueRepository(session).get_by_crawl_id(crawl_id)

    assert len(persisted) == len(issues)


def _create_crawl() -> int:
    with get_session(DATABASE_URL) as session:
        crawl = CrawlRepository(session).create(
            url_base="https://example.com",
            status=CrawlStatus.DONE,
            total_urls=4,
            config_json="{}",
        )
        return crawl.id


def _page_data(url: str, crawl_id: int, **overrides) -> dict:
    return {
        "crawl_id": crawl_id,
        "url": url,
        "url_canonica": url,
        "status_http": overrides.pop("status_http", 200),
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
        "crawl_depth": overrides.pop("crawl_depth", 0),
        "response_time_ms": 120,
        "size_bytes": 1024,
        "inlinks_count": overrides.pop("inlinks_count", 0),
        "outlinks_count": overrides.pop("outlinks_count", 0),
        "has_schema_org": False,
        **overrides,
    }


def _assert_issue(issues: list, issue_type: str, severity: IssueSeverity) -> None:
    issue = next(issue for issue in issues if issue.tipo == issue_type)
    assert issue.severidade == severity
