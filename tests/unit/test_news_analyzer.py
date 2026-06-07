from __future__ import annotations

from app.analyzer.news_analyzer import NEWS_ISSUE_DEFINITIONS, NewsAnalyzer
from app.storage.database import get_engine, get_session, init_db
from app.storage.models import Base, CrawlStatus, IssueSeverity
from app.storage.repositories import CrawlRepository, ImageRepository, PageRepository, SitemapRepository

DATABASE_URL = "sqlite+pysqlite:///:memory:"


def setup_function() -> None:
    init_db(DATABASE_URL)
    Base.metadata.drop_all(bind=get_engine(DATABASE_URL))
    Base.metadata.create_all(bind=get_engine(DATABASE_URL))


def test_news_issue_types_are_registered() -> None:
    assert NEWS_ISSUE_DEFINITIONS["news_missing_schema"].severity == IssueSeverity.CRITICAL
    assert NEWS_ISSUE_DEFINITIONS["news_missing_image"].severity == IssueSeverity.WARNING
    assert NEWS_ISSUE_DEFINITIONS["news_missing_og_article"].severity == IssueSeverity.INFO


def test_news_analyzer_generates_expected_issues() -> None:
    crawl_id = _create_crawl()
    with get_session(DATABASE_URL) as session:
        page = PageRepository(session).create(
            crawl_id=crawl_id,
            url="https://example.com/news/story",
            status_http=200,
            content_type="text/html; charset=utf-8",
            title="Story",
            title_length=5,
            meta_description="D" * 80,
            meta_description_length=80,
            h1="Story",
            h1_count=1,
            canonical_tag="https://example.com/news/story",
            meta_robots="index,follow",
            indexable=True,
            has_schema_org=True,
            og_type="website",
            news_schema_types="NewsArticle",
            news_missing_fields="author.name, dateModified",
            news_headline="X" * 111,
            news_date_published="07/06/2026 10:30",
            news_date_modified=None,
            news_author=None,
            news_publisher=None,
            news_publisher_logo="https://example.com/logo.png",
            news_publisher_logo_width=500,
            news_publisher_logo_height=50,
            news_image="https://example.com/img/story.jpg",
        )
        ImageRepository(session).bulk_create(
            [
                {
                    "page_id": page.id,
                    "src": "https://example.com/img/story.jpg",
                    "alt": "story",
                    "title": None,
                    "width": 800,
                    "height": 600,
                    "missing_alt": False,
                }
            ]
        )
        SitemapRepository(session).replace_entries(
            crawl_id,
            [
                {
                    "crawl_id": crawl_id,
                    "page_id": page.id,
                    "url": page.url,
                    "news_title": "Story",
                    "news_publication_date": None,
                }
            ],
        )

    issues = NewsAnalyzer(DATABASE_URL).analyze(crawl_id)
    issue_types = {issue.tipo for issue in issues}

    assert {
        "news_date_format_invalid",
        "news_missing_author",
        "news_missing_publisher",
        "news_image_too_small",
        "news_title_too_long",
        "news_date_modified_missing",
        "discover_missing_large_image",
        "news_missing_og_article",
        "news_publisher_center_logo",
        "news_sitemap_missing_date",
    }.issubset(issue_types)


def test_news_missing_schema_issue() -> None:
    crawl_id = _create_crawl()
    with get_session(DATABASE_URL) as session:
        PageRepository(session).create(
            crawl_id=crawl_id,
            url="https://example.com/news/no-schema",
            status_http=200,
            content_type="text/html",
            title="Story",
            title_length=5,
            meta_description="D" * 80,
            meta_description_length=80,
            h1="Story",
            h1_count=1,
            canonical_tag="https://example.com/news/no-schema",
            meta_robots="index,follow",
            indexable=True,
            has_schema_org=False,
        )

    issues = NewsAnalyzer(DATABASE_URL).analyze(crawl_id)

    assert any(issue.tipo == "news_missing_schema" for issue in issues)


def _create_crawl() -> int:
    with get_session(DATABASE_URL) as session:
        crawl = CrawlRepository(session).create(
            url_base="https://example.com",
            status=CrawlStatus.DONE,
            total_urls=1,
            config_json='{"news": true}',
        )
        return crawl.id
