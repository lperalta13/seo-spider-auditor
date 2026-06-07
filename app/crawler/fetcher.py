import asyncio
import time
from typing import Any

import aiohttp
import structlog

from app.settings import CrawlerSettings

logger = structlog.get_logger(__name__)


class Fetcher:
    def __init__(self, settings: CrawlerSettings | None = None) -> None:
        self.settings = settings or CrawlerSettings()

    async def fetch(self, url: str) -> dict[str, Any]:
        start_time = time.perf_counter()
        last_error: str | None = None

        for retry_index in range(self.settings.max_retries + 1):
            if self.settings.request_delay_ms > 0:
                await asyncio.sleep(self.settings.request_delay_ms / 1000)

            result = await self._try_fetch(url, start_time)
            if not self._should_retry(result, retry_index):
                return result

            last_error = result["error"]
            await self._backoff(retry_index)

        return self._error_result(url, start_time, last_error or "request_failed")

    async def fetch_head(self, url: str) -> dict[str, Any]:
        start_time = time.perf_counter()
        try:
            timeout = aiohttp.ClientTimeout(total=self.settings.request_timeout_s)
            headers = self._headers()
            async with aiohttp.ClientSession(
                timeout=timeout, headers=headers
            ) as session:
                async with session.head(url, max_redirects=5) as response:
                    return {
                        "url": url,
                        "status_http": response.status,
                        "content_type": response.headers.get("Content-Type"),
                        "response_time_ms": self._elapsed_ms(start_time),
                        "redirect_url": str(response.url) if str(response.url) != url else None,
                        "error": None,
                    }
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            logger.warning("fetch_head_failed", url=url, error=str(exc))
            return {
                "url": url,
                "status_http": None,
                "content_type": None,
                "response_time_ms": self._elapsed_ms(start_time),
                "redirect_url": None,
                "error": str(exc),
            }

    async def _try_fetch(self, url: str, start_time: float) -> dict[str, Any]:
        try:
            timeout = aiohttp.ClientTimeout(total=self.settings.request_timeout_s)
            headers = self._headers()
            async with aiohttp.ClientSession(
                timeout=timeout, headers=headers
            ) as session:
                async with session.get(url, max_redirects=5) as response:
                    body = await response.read()
                    return self._response_result(url, response, body, start_time)
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            logger.warning("fetch_failed", url=url, error=str(exc))
            return self._error_result(url, start_time, str(exc))

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": self.settings.user_agent,
            "Accept-Language": "pt-BR",
        }

    def _response_result(
        self,
        url: str,
        response: aiohttp.ClientResponse,
        body: bytes,
        start_time: float,
    ) -> dict[str, Any]:
        content_type = response.headers.get("Content-Type", "")
        html = self._decode_html(body, response.charset, content_type)
        redirect_url = str(response.url) if str(response.url) != url else None

        return {
            "url": url,
            "status_http": response.status,
            "content_type": content_type,
            "html": html,
            "response_time_ms": self._elapsed_ms(start_time),
            "size_bytes": len(body),
            "redirect_url": redirect_url,
            "error": None,
        }

    def _decode_html(self, body: bytes, charset: str | None, content_type: str) -> str:
        if "text/html" not in content_type.lower():
            return ""

        encoding = charset or "utf-8"
        return body.decode(encoding, errors="replace")

    def _should_retry(self, result: dict[str, Any], retry_index: int) -> bool:
        if retry_index >= self.settings.max_retries:
            return False

        status_http = result["status_http"]
        return result["error"] is not None or (
            status_http is not None and status_http >= 500
        )

    async def _backoff(self, retry_index: int) -> None:
        delay_s = 2**retry_index
        logger.info("fetch_retry_scheduled", retry=retry_index + 1, delay_s=delay_s)
        await asyncio.sleep(delay_s)

    def _error_result(
        self,
        url: str,
        start_time: float,
        error: str,
    ) -> dict[str, Any]:
        return {
            "url": url,
            "status_http": None,
            "content_type": None,
            "html": "",
            "response_time_ms": self._elapsed_ms(start_time),
            "size_bytes": 0,
            "redirect_url": None,
            "error": error,
        }

    def _elapsed_ms(self, start_time: float) -> int:
        return round((time.perf_counter() - start_time) * 1000)
