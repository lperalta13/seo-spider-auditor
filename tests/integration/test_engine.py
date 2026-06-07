import pytest
from aiohttp import web

from app.crawler.engine import CrawlEngine
from app.settings import CrawlerSettings

pytestmark = pytest.mark.asyncio


async def test_engine_crawls_internal_links_with_depth_and_limit(
    aiohttp_server,
) -> None:
    fetched_paths: list[str] = []

    async def robots(_: web.Request) -> web.Response:
        return web.Response(text="User-agent: *\nAllow: /\n", content_type="text/plain")

    async def root(request: web.Request) -> web.Response:
        fetched_paths.append(request.path)
        return web.Response(
            text="""
            <html>
                <a href="/about/">About</a>
                <a href="/blog#top">Blog</a>
                <a href="https://external.test/page">External</a>
                <a href="mailto:contato@example.com">Email</a>
            </html>
            """,
            content_type="text/html",
        )

    async def about(request: web.Request) -> web.Response:
        fetched_paths.append(request.path)
        return web.Response(
            text='<html><a href="/contact">Contact</a></html>',
            content_type="text/html",
        )

    async def blog(request: web.Request) -> web.Response:
        fetched_paths.append(request.path)
        return web.Response(text="<html>Blog</html>", content_type="text/html")

    async def contact(request: web.Request) -> web.Response:
        fetched_paths.append(request.path)
        return web.Response(text="<html>Contact</html>", content_type="text/html")

    app = web.Application()
    app.router.add_get("/robots.txt", robots)
    app.router.add_get("/", root)
    app.router.add_get("/about", about)
    app.router.add_get("/blog", blog)
    app.router.add_get("/contact", contact)
    base_url = await aiohttp_server(app)

    settings = CrawlerSettings(
        max_urls=3,
        max_depth=1,
        max_concurrent_requests=2,
        request_delay_ms=0,
        max_retries=0,
    )
    results = await CrawlEngine(settings=settings).crawl(base_url)

    crawled_urls = {result["url"] for result in results}

    assert len(results) == 3
    assert f"{base_url}/" in crawled_urls
    assert f"{base_url}/about" in crawled_urls
    assert f"{base_url}/blog" in crawled_urls
    assert f"{base_url}/contact" not in crawled_urls
    assert "https://external.test/page" not in crawled_urls
    assert fetched_paths == ["/", "/about", "/blog"]
    root_result = next(result for result in results if result["url"] == f"{base_url}/")
    assert root_result["seo"]["h1_count"] == 0
    assert len(root_result["links"]) == 3
    assert root_result["images"] == []
