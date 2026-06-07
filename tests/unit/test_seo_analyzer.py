from __future__ import annotations

from app.analyzer.seo_analyzer import ISSUE_DEFINITIONS, SEOAnalyzer
from app.analyzer.rules import SEORules
from app.storage.database import get_engine, get_session, init_db
from app.storage.models import Base, CrawlStatus, IssueSeverity
from app.storage.repositories import (
    CrawlRepository,
    ImageRepository,
    IssueRepository,
    PageRepository,
    SitemapRepository,
)

DATABASE_URL = "sqlite+pysqlite:///:memory:"


def setup_function() -> None:
    init_db(DATABASE_URL)
    Base.metadata.drop_all(bind=get_engine(DATABASE_URL))
    Base.metadata.create_all(bind=get_engine(DATABASE_URL))


def test_title_missing_issue() -> None:
    issues = _analyze(
        [{"url": "https://example.com/missing-title", "title": None, "title_length": 0}]
    )
    _assert_issue(issues, "title_missing", IssueSeverity.CRITICAL)


def test_h1_missing_issue() -> None:
    issues = _analyze([{"url": "https://example.com/no-h1", "h1": None, "h1_count": 0}])
    _assert_issue(issues, "h1_missing", IssueSeverity.CRITICAL)


def test_canonical_self_referencing_wrong_issue() -> None:
    issues = _analyze(
        [
            {
                "url": "https://example.com/wrong-canonical",
                "canonical_tag": "https://example.com/other",
            }
        ]
    )
    _assert_issue(
        issues,
        "canonical_self_referencing_wrong",
        IssueSeverity.CRITICAL,
    )


def test_status_4xx_issue() -> None:
    issues = _analyze([{"url": "https://example.com/not-found", "status_http": 404}])
    _assert_issue(issues, "status_4xx", IssueSeverity.CRITICAL)


def test_status_5xx_issue() -> None:
    issues = _analyze([{"url": "https://example.com/error", "status_http": 503}])
    _assert_issue(issues, "status_5xx", IssueSeverity.CRITICAL)


def test_title_duplicate_issue() -> None:
    issues = _analyze(
        [
            {"url": "https://example.com/a", "title": "Duplicated Title Value"},
            {"url": "https://example.com/b", "title": "Duplicated Title Value"},
        ],
        rules=SEORules(title_min_length=10),
    )
    assert len([issue for issue in issues if issue.tipo == "title_duplicate"]) == 2


def test_title_too_short_issue() -> None:
    issues = _analyze(
        [{"url": "https://example.com/short-title", "title": "Short"}],
        rules=SEORules(title_min_length=10),
    )
    _assert_issue(issues, "title_too_short", IssueSeverity.WARNING)


def test_title_too_long_issue() -> None:
    issues = _analyze(
        [{"url": "https://example.com/long-title", "title": "X" * 70, "title_length": 70}]
    )
    _assert_issue(issues, "title_too_long", IssueSeverity.WARNING)


def test_description_missing_issue() -> None:
    issues = _analyze(
        [{"url": "https://example.com/no-description", "meta_description": None}]
    )
    _assert_issue(issues, "description_missing", IssueSeverity.WARNING)


def test_description_duplicate_issue() -> None:
    description = "D" * 80
    issues = _analyze(
        [
            {"url": "https://example.com/a", "meta_description": description},
            {"url": "https://example.com/b", "meta_description": description},
        ]
    )
    assert len([issue for issue in issues if issue.tipo == "description_duplicate"]) == 2


def test_description_too_short_issue() -> None:
    issues = _analyze(
        [
            {
                "url": "https://example.com/short-description",
                "meta_description": "curta demais",
                "meta_description_length": 12,
            }
        ]
    )
    _assert_issue(issues, "description_too_short", IssueSeverity.WARNING)


def test_description_too_long_issue() -> None:
    issues = _analyze(
        [
            {
                "url": "https://example.com/long-description",
                "meta_description": "D" * 170,
                "meta_description_length": 170,
            }
        ]
    )
    _assert_issue(issues, "description_too_long", IssueSeverity.WARNING)


def test_h1_multiple_issue() -> None:
    issues = _analyze(
        [{"url": "https://example.com/multiple-h1", "h1_count": 2, "h1": "Heading"}]
    )
    _assert_issue(issues, "h1_multiple", IssueSeverity.WARNING)


def test_canonical_missing_issue() -> None:
    issues = _analyze(
        [{"url": "https://example.com/no-canonical", "canonical_tag": None}]
    )
    _assert_issue(issues, "canonical_missing", IssueSeverity.WARNING)


def test_redirect_chain_issue() -> None:
    issues = _analyze(
        [
            {
                "url": "https://example.com/a",
                "status_http": 301,
                "redirect_url": "https://example.com/b",
            },
            {
                "url": "https://example.com/b",
                "status_http": 302,
                "redirect_url": "https://example.com/c",
            },
            {
                "url": "https://example.com/c",
                "status_http": 307,
                "redirect_url": "https://example.com/d",
            },
            {"url": "https://example.com/d"},
        ],
        rules=SEORules(title_min_length=10),
    )
    matching = [issue for issue in issues if issue.tipo == "redirect_chain"]
    assert len(matching) == 1
    assert matching[0].severidade == IssueSeverity.WARNING


def test_page_not_indexable_issue_without_other_problems() -> None:
    issues = _analyze(
        [
            {
                "url": "https://example.com/noindex",
                "meta_robots": "noindex, follow",
                "indexable": False,
            }
        ]
    )
    assert len(issues) == 1
    _assert_issue(issues, "page_not_indexable", IssueSeverity.INFO)


def test_image_missing_alt_issue() -> None:
    issues = _analyze(
        [{"url": "https://example.com/image-page"}],
        images_data=[{"page_url": "https://example.com/image-page", "missing_alt": True}],
    )
    _assert_issue(issues, "image_missing_alt", IssueSeverity.INFO)


def test_noindex_in_sitemap_issue_type_is_registered() -> None:
    issue_definition = ISSUE_DEFINITIONS["noindex_in_sitemap"]
    assert issue_definition.severity == IssueSeverity.CRITICAL


def test_noindex_in_sitemap_issue() -> None:
    issues = _analyze(
        [
            {
                "url": "https://example.com/noindex-in-sitemap",
                "meta_robots": "noindex, follow",
                "indexable": False,
                "sitemap_url": True,
            }
        ],
        sitemap_urls=["https://example.com/noindex-in-sitemap"],
    )
    _assert_issue(issues, "noindex_in_sitemap", IssueSeverity.CRITICAL)


def test_url_not_in_sitemap_issue() -> None:
    issues = _analyze(
        [{"url": "https://example.com/outside-sitemap", "inlinks_count": 1}]
    )
    _assert_issue(issues, "url_not_in_sitemap", IssueSeverity.WARNING)


def test_url_in_sitemap_not_crawled_issue() -> None:
    issues = _analyze(
        [{"url": "https://example.com/home"}],
        sitemap_urls=["https://example.com/home", "https://example.com/missing"],
    )
    _assert_issue(issues, "url_in_sitemap_not_crawled", IssueSeverity.WARNING)


def test_orphan_page_confirmed_issue() -> None:
    issues = _analyze(
        [{"url": "https://example.com/orphan", "inlinks_count": 0, "crawl_depth": 1}],
        sitemap_urls=["https://example.com/other"],
    )
    _assert_issue(issues, "orphan_page_confirmed", IssueSeverity.WARNING)


def test_analyzer_replaces_existing_issues_for_same_crawl() -> None:
    crawl_id = _create_crawl()
    with get_session(DATABASE_URL) as session:
        page = PageRepository(session).create(
            **_page_data("https://example.com/test", crawl_id=crawl_id, title=None)
        )
        IssueRepository(session).create(
            page_id=page.id,
            crawl_id=crawl_id,
            tipo="title_missing",
            severidade=IssueSeverity.CRITICAL,
            descricao="legacy",
        )

    analyzer = SEOAnalyzer(DATABASE_URL)
    issues = analyzer.analyze(crawl_id)

    with get_session(DATABASE_URL) as session:
        persisted = IssueRepository(session).get_by_crawl_id(crawl_id)

    assert len(issues) == len(persisted)
    assert persisted[0].descricao != "legacy"


def _analyze(
    pages_data: list[dict],
    images_data: list[dict] | None = None,
    sitemap_urls: list[str] | None = None,
    rules: SEORules | None = None,
) -> list:
    crawl_id = _create_crawl()
    page_ids_by_url: dict[str, int] = {}

    with get_session(DATABASE_URL) as session:
        page_repository = PageRepository(session)
        image_repository = ImageRepository(session)
        sitemap_repository = SitemapRepository(session)

        for page_data in pages_data:
            page_url = page_data["url"]
            page_overrides = dict(page_data)
            page_overrides.pop("url")
            page = page_repository.create(
                **_page_data(page_url, crawl_id=crawl_id, **page_overrides)
            )
            page_ids_by_url[page.url] = page.id

        for image_data in images_data or []:
            image_repository.bulk_create(
                [
                    {
                        "page_id": page_ids_by_url[image_data["page_url"]],
                        "src": image_data.get("src", "https://example.com/image.jpg"),
                        "alt": image_data.get("alt"),
                        "title": image_data.get("title"),
                        "width": image_data.get("width"),
                        "height": image_data.get("height"),
                        "missing_alt": image_data.get("missing_alt", False),
                    }
                ]
            )

        sitemap_repository.replace_entries(
            crawl_id,
            [
                {
                    "crawl_id": crawl_id,
                    "page_id": page_ids_by_url.get(sitemap_url),
                    "url": sitemap_url,
                }
                for sitemap_url in (sitemap_urls or [])
            ],
        )

    analyzer = SEOAnalyzer(DATABASE_URL, rules=rules)
    issues = analyzer.analyze(crawl_id)

    with get_session(DATABASE_URL) as session:
        persisted = IssueRepository(session).get_by_crawl_id(crawl_id)

    assert len(issues) == len(persisted)
    return issues


def _create_crawl() -> int:
    with get_session(DATABASE_URL) as session:
        crawl = CrawlRepository(session).create(
            url_base="https://example.com",
            status=CrawlStatus.DONE,
            total_urls=0,
            config_json="{}",
        )
        return crawl.id


def _page_data(url: str, **overrides) -> dict:
    title = overrides.pop("title", "Valid SEO Title With Enough Length")
    description = overrides.pop(
        "meta_description",
        "D" * 80,
    )
    canonical = overrides.pop("canonical_tag", url)

    data = {
        "crawl_id": overrides.pop("crawl_id", 1),
        "url": url,
        "url_canonica": overrides.pop("url_canonica", canonical),
        "status_http": overrides.pop("status_http", 200),
        "redirect_url": overrides.pop("redirect_url", None),
        "content_type": overrides.pop("content_type", "text/html"),
        "title": title,
        "title_length": overrides.pop("title_length", len(title) if title else 0),
        "meta_description": description,
        "meta_description_length": overrides.pop(
            "meta_description_length",
            len(description) if description else 0,
        ),
        "h1": overrides.pop("h1", "Main Heading"),
        "h1_count": overrides.pop("h1_count", 1),
        "h2_count": overrides.pop("h2_count", 0),
        "canonical_tag": canonical,
        "meta_robots": overrides.pop("meta_robots", "index, follow"),
        "indexable": overrides.pop("indexable", True),
        "crawl_depth": overrides.pop("crawl_depth", 0),
        "response_time_ms": overrides.pop("response_time_ms", 100),
        "size_bytes": overrides.pop("size_bytes", 2048),
        "inlinks_count": overrides.pop("inlinks_count", 0),
        "outlinks_count": overrides.pop("outlinks_count", 0),
        "sitemap_url": overrides.pop("sitemap_url", False),
        "has_schema_org": overrides.pop("has_schema_org", False),
    }
    data.update(overrides)
    return data


def _assert_issue(issues: list, issue_type: str, severity: IssueSeverity) -> None:
    issue = next(issue for issue in issues if issue.tipo == issue_type)
    assert issue.severidade == severity
