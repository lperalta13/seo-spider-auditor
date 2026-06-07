from __future__ import annotations

from pathlib import Path

import pytest
from aiohttp import web

from app.crawler.sitemap import SitemapReader
from app.settings import CrawlerSettings

pytestmark = pytest.mark.asyncio

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def _fixture_text(name: str) -> str:
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


def _fixture_bytes(name: str) -> bytes:
    return (FIXTURES_DIR / name).read_bytes()


async def test_reads_simple_sitemap(aiohttp_server) -> None:
    async def sitemap(_: web.Request) -> web.Response:
        return web.Response(
            text=_fixture_text("sitemap_simple.xml"),
            content_type="application/xml",
        )

    app = web.Application()
    app.router.add_get("/sitemap.xml", sitemap)
    base_url = await aiohttp_server(app)

    reader = SitemapReader(CrawlerSettings(request_timeout_s=5))
    entries = await reader.read(f"{base_url}/sitemap.xml")

    assert len(entries) == 2
    assert entries[0]["url"] == "https://example.com/"
    assert entries[0]["lastmod"] == "2026-06-01"
    assert entries[0]["changefreq"] == "daily"
    assert entries[0]["priority"] == 1.0


async def test_reads_sitemap_index_recursively(aiohttp_server) -> None:
    async def sitemap_index(request: web.Request) -> web.Response:
        origin = f"{request.scheme}://{request.host}"
        return web.Response(
            text=_fixture_text("sitemap_index.xml").replace("{{BASE_URL}}", origin),
            content_type="application/xml",
        )

    async def sitemap_simple(_: web.Request) -> web.Response:
        return web.Response(
            text=_fixture_text("sitemap_simple.xml"),
            content_type="application/xml",
        )

    async def sitemap_news(_: web.Request) -> web.Response:
        return web.Response(
            text=_fixture_text("sitemap_news.xml"),
            content_type="application/xml",
        )

    app = web.Application()
    app.router.add_get("/sitemap_index.xml", sitemap_index)
    app.router.add_get("/sitemap_simple.xml", sitemap_simple)
    app.router.add_get("/sitemap_news.xml", sitemap_news)
    base_url = await aiohttp_server(app)

    reader = SitemapReader(CrawlerSettings(request_timeout_s=5))
    entries = await reader.read(f"{base_url}/sitemap_index.xml")

    urls = {entry["url"] for entry in entries}
    assert "https://example.com/" in urls
    assert "https://example.com/news/story-1" in urls


async def test_reads_news_sitemap_fields(aiohttp_server) -> None:
    async def sitemap(_: web.Request) -> web.Response:
        return web.Response(
            text=_fixture_text("sitemap_news.xml"),
            content_type="application/xml",
        )

    app = web.Application()
    app.router.add_get("/sitemap_news.xml", sitemap)
    base_url = await aiohttp_server(app)

    reader = SitemapReader(CrawlerSettings(request_timeout_s=5))
    entries = await reader.read(f"{base_url}/sitemap_news.xml")

    assert len(entries) == 1
    assert entries[0]["news:title"] == "Story One"
    assert entries[0]["news:publication_date"] == "2026-06-05T12:00:00+00:00"
    assert entries[0]["news:publication_name"] == "Example News"


async def test_reads_gzip_sitemap(aiohttp_server) -> None:
    async def sitemap(_: web.Request) -> web.Response:
        return web.Response(
            body=_fixture_bytes("sitemap_gz.xml.gz"),
            content_type="application/gzip",
        )

    app = web.Application()
    app.router.add_get("/sitemap_gz.xml.gz", sitemap)
    base_url = await aiohttp_server(app)

    reader = SitemapReader(CrawlerSettings(request_timeout_s=5))
    entries = await reader.read(f"{base_url}/sitemap_gz.xml.gz")

    assert len(entries) == 1
    assert entries[0]["url"] == "https://example.com/gzip"


async def test_discovers_default_sitemap_locations(aiohttp_server) -> None:
    async def sitemap(_: web.Request) -> web.Response:
        return web.Response(
            text=_fixture_text("sitemap_simple.xml"),
            content_type="application/xml",
        )

    async def sitemap_index(_: web.Request) -> web.Response:
        return web.Response(status=404)

    app = web.Application()
    app.router.add_get("/sitemap.xml", sitemap)
    app.router.add_get("/sitemap_index.xml", sitemap_index)
    base_url = await aiohttp_server(app)

    reader = SitemapReader(CrawlerSettings(request_timeout_s=5))
    entries = await reader.discover(base_url)

    assert len(entries) == 2
