import pytest
from aiohttp import web

from app.crawler.fetcher import Fetcher
from app.settings import CrawlerSettings

pytestmark = pytest.mark.asyncio


def _settings(**overrides) -> CrawlerSettings:
    defaults = {
        "request_delay_ms": 0,
        "request_timeout_s": 5,
        "max_retries": 0,
    }
    defaults.update(overrides)
    return CrawlerSettings(**defaults)


async def test_fetch_returns_html_response(aiohttp_server) -> None:
    async def page(_: web.Request) -> web.Response:
        return web.Response(
            text="<html><body>ok</body></html>", content_type="text/html"
        )

    app = web.Application()
    app.router.add_get("/", page)
    base_url = await aiohttp_server(app)

    result = await Fetcher(_settings()).fetch(f"{base_url}/")

    assert result["url"] == f"{base_url}/"
    assert result["status_http"] == 200
    assert result["content_type"].startswith("text/html")
    assert result["html"] == "<html><body>ok</body></html>"
    assert result["size_bytes"] > 0
    assert result["redirect_url"] is None
    assert result["error"] is None


async def test_fetch_returns_4xx_without_exception(aiohttp_server) -> None:
    async def missing(_: web.Request) -> web.Response:
        return web.Response(status=404, text="not found", content_type="text/html")

    app = web.Application()
    app.router.add_get("/missing", missing)
    base_url = await aiohttp_server(app)

    result = await Fetcher(_settings()).fetch(f"{base_url}/missing")

    assert result["status_http"] == 404
    assert result["html"] == "not found"
    assert result["error"] is None


async def test_fetch_retries_5xx_with_exponential_backoff(
    aiohttp_server,
    monkeypatch,
) -> None:
    attempts = 0
    sleeps: list[float] = []

    async def flaky(_: web.Request) -> web.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return web.Response(status=500, text="fail")
        return web.Response(text="ok", content_type="text/html")

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr("app.crawler.fetcher.asyncio.sleep", fake_sleep)

    app = web.Application()
    app.router.add_get("/flaky", flaky)
    base_url = await aiohttp_server(app)

    result = await Fetcher(_settings(max_retries=2)).fetch(f"{base_url}/flaky")

    assert result["status_http"] == 200
    assert result["html"] == "ok"
    assert attempts == 3
    assert sleeps == [1, 2]
