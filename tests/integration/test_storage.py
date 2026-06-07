import pytest
from aiohttp import web

from app.crawler.engine import CrawlEngine
from app.settings import CrawlerSettings
from app.storage.database import get_engine, get_session, init_db
from app.storage.models import Base, CrawlStatus, IssueSeverity
from app.storage.repositories import (
    CrawlRepository,
    ImageRepository,
    IssueRepository,
    LinkRepository,
    PageRepository,
)

DATABASE_URL = "sqlite+pysqlite:///:memory:"


def setup_function() -> None:
    init_db(DATABASE_URL)
    Base.metadata.drop_all(bind=get_engine(DATABASE_URL))
    Base.metadata.create_all(bind=get_engine(DATABASE_URL))


def test_storage_full_flow() -> None:
    with get_session(DATABASE_URL) as session:
        crawl_repo = CrawlRepository(session)
        page_repo = PageRepository(session)
        issue_repo = IssueRepository(session)

        crawl = crawl_repo.create(
            url_base="https://example.com",
            status=CrawlStatus.RUNNING,
            total_urls=0,
            config_json='{"depth": 2}',
        )
        pages = page_repo.bulk_create(
            [
                {
                    "crawl_id": crawl.id,
                    "url": "https://example.com",
                    "status_http": 200,
                    "response_time_ms": 101,
                    "size_bytes": 2048,
                    "crawl_depth": 0,
                },
                {
                    "crawl_id": crawl.id,
                    "url": "https://example.com/about",
                    "status_http": 200,
                    "response_time_ms": 98,
                    "size_bytes": 1024,
                    "crawl_depth": 1,
                },
            ]
        )
        issue_repo.create(
            page_id=pages[1].id,
            crawl_id=crawl.id,
            tipo="missing_meta_description",
            severidade=IssueSeverity.INFO,
            descricao="Meta description ausente",
        )
        crawl_repo.finish(crawl.id, total_urls=len(pages), status=CrawlStatus.DONE)

    with get_session(DATABASE_URL) as session:
        crawl_repo = CrawlRepository(session)
        page_repo = PageRepository(session)
        issue_repo = IssueRepository(session)

        persisted_crawl = crawl_repo.get_by_id(crawl.id)
        persisted_pages = page_repo.get_by_crawl_id(crawl.id)
        persisted_issues = issue_repo.get_by_crawl_id(crawl.id)

        assert persisted_crawl.status == CrawlStatus.DONE
        assert persisted_crawl.total_urls == 2
        assert [page.url for page in persisted_pages] == [
            "https://example.com",
            "https://example.com/about",
        ]
        assert persisted_issues[0].tipo == "missing_meta_description"

@pytest.mark.asyncio
async def test_engine_persists_pages_links_and_images(aiohttp_server, tmp_path) -> None:
    async def robots(_: web.Request) -> web.Response:
        return web.Response(text="User-agent: *\nAllow: /\n", content_type="text/plain")

    async def root(_: web.Request) -> web.Response:
        return web.Response(
            text="""
            <html lang="pt-BR">
              <head>
                <title>Home</title>
                <meta name="description" content="Descricao da home" />
                <script type="application/ld+json">
                  {"@context":"https://schema.org","@type":"NewsArticle"}
                </script>
              </head>
              <body>
                <h1>Home</h1>
                <a href="/about">About</a>
                <img src="/hero.jpg" alt="Hero" width="1200" height="630" />
              </body>
            </html>
            """,
            content_type="text/html",
        )

    async def about(_: web.Request) -> web.Response:
        return web.Response(
            text="<html><head><title>About</title></head><body><h1>About</h1></body></html>",
            content_type="text/html",
        )

    app = web.Application()
    app.router.add_get("/robots.txt", robots)
    app.router.add_get("/", root)
    app.router.add_get("/about", about)
    base_url = await aiohttp_server(app)

    database_url = f"sqlite:///{tmp_path / 'storage.db'}"
    init_db(database_url)
    settings = CrawlerSettings(
        database_url=database_url,
        max_urls=5,
        max_depth=1,
        max_concurrent_requests=1,
        request_delay_ms=0,
        max_retries=0,
    )

    with get_session(database_url) as session:
        crawl = CrawlRepository(session).create(
            url_base=base_url,
            status=CrawlStatus.RUNNING,
            total_urls=0,
            config_json="{}",
        )

    engine = CrawlEngine(settings=settings)
    results = await engine.crawl_and_persist(base_url, crawl.id)

    with get_session(database_url) as session:
        pages = PageRepository(session).get_by_crawl_id(crawl.id)
        links = LinkRepository(session).get_by_crawl_id(crawl.id)
        images = ImageRepository(session).get_by_page_id(pages[0].id)

        assert len(results) == 2
        assert pages[0].title == "Home"
        assert pages[0].meta_description == "Descricao da home"
        assert pages[0].has_schema_org is True
        assert pages[0].outlinks_count == 1
        assert len(links) == 1
        assert links[0].target_url == f"{base_url}/about"
        assert len(images) == 1
        assert images[0].src == f"{base_url}/hero.jpg"
