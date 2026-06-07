import asyncio
from collections.abc import Callable
from typing import Any

import structlog

from app.crawler.fetcher import Fetcher
from app.crawler.robots import RobotsCache
from app.parser.image_parser import ImageParser
from app.parser.link_parser import LinkParser
from app.parser.seo_parser import SEOParser
from app.storage.database import get_session
from app.storage.repositories import ImageRepository, LinkRepository, PageRepository
from app.crawler.url_utils import (
    extract_domain,
    is_internal_url,
    is_valid_url,
)
from app.crawler.url_utils import normalize_url
from app.settings import CrawlerSettings

logger = structlog.get_logger(__name__)

ProgressCallback = Callable[[int, int], None]


class CrawlEngine:
    def __init__(
        self,
        settings: CrawlerSettings | None = None,
        fetcher: Fetcher | None = None,
        robots_cache: RobotsCache | None = None,
        progress_callback: ProgressCallback | None = None,
        seo_parser: SEOParser | None = None,
        link_parser: LinkParser | None = None,
        image_parser: ImageParser | None = None,
    ) -> None:
        self.settings = settings or CrawlerSettings()
        self.fetcher = fetcher or Fetcher(self.settings)
        self.robots_cache = robots_cache or RobotsCache(self.settings.request_timeout_s)
        self.progress_callback = progress_callback
        self.seo_parser = seo_parser or SEOParser()
        self.link_parser = link_parser or LinkParser()
        self.image_parser = image_parser or ImageParser()
        self.results: list[dict[str, Any]] = []
        self.visited_urls: set[str] = set()
        self.seen_urls: set[str] = set()
        self._lock = asyncio.Lock()

    async def crawl(self, start_url: str) -> list[dict[str, Any]]:
        return await self._crawl(start_url)

    async def crawl_and_persist(
        self,
        start_url: str,
        crawl_id: int,
    ) -> list[dict[str, Any]]:
        results = await self._crawl(start_url)
        self._persist_results(crawl_id, results)
        return results

    async def _crawl(self, start_url: str) -> list[dict[str, Any]]:
        self.results = []
        self.visited_urls = set()
        self.seen_urls = set()

        normalized_start_url = normalize_url(start_url, start_url)
        queue: asyncio.Queue[tuple[str, int]] = asyncio.Queue()
        await queue.put((normalized_start_url, 0))
        self.seen_urls.add(normalized_start_url)
        base_domain = extract_domain(normalized_start_url)

        workers = [
            asyncio.create_task(self._worker(queue, base_domain))
            for _ in range(self.settings.max_concurrent_requests)
        ]
        await queue.join()

        for worker in workers:
            worker.cancel()
        await asyncio.gather(*workers, return_exceptions=True)

        return self.results

    def _persist_results(self, crawl_id: int, results: list[dict[str, Any]]) -> None:
        crawled_urls = {result["url"] for result in results}
        inlinks_count = self._inlinks_count(results, crawled_urls)
        pages_data = [
            {
                "crawl_id": crawl_id,
                "url": result["url"],
                "status_http": result["status_http"],
                "redirect_url": result["redirect_url"],
                "content_type": result["content_type"],
                "url_canonica": result.get("seo", {}).get("canonical"),
                "title": result.get("seo", {}).get("title"),
                "title_length": result.get("seo", {}).get("title_length"),
                "meta_description": result.get("seo", {}).get("meta_description"),
                "meta_description_length": result.get("seo", {}).get(
                    "meta_description_length"
                ),
                "h1": result.get("seo", {}).get("h1"),
                "h1_count": result.get("seo", {}).get("h1_count"),
                "h2_count": result.get("seo", {}).get("h2_count"),
                "canonical_tag": result.get("seo", {}).get("canonical"),
                "meta_robots": result.get("seo", {}).get("meta_robots"),
                "indexable": result.get("seo", {}).get("indexable"),
                "response_time_ms": result["response_time_ms"],
                "size_bytes": result["size_bytes"],
                "crawl_depth": result.get("depth"),
                "inlinks_count": inlinks_count.get(result["url"], 0),
                "outlinks_count": len(result.get("links", [])),
                "sitemap_url": False,
                "has_schema_org": bool(result.get("seo", {}).get("schema_types")),
                "og_type": result.get("seo", {}).get("og_type"),
                "news_schema_types": self._news_schema_types(result),
                "news_missing_fields": self._news_missing_fields(result),
                "news_headline": self._news_value(result, "headline"),
                "news_date_published": self._news_value(result, "date_published"),
                "news_date_modified": self._news_value(result, "date_modified"),
                "news_author": self._news_value(result, "author_name"),
                "news_publisher": self._news_value(result, "publisher_name"),
                "news_publisher_logo": self._news_value(result, "publisher_logo"),
                "news_publisher_logo_width": self._news_value(
                    result,
                    "publisher_logo_width",
                ),
                "news_publisher_logo_height": self._news_value(
                    result,
                    "publisher_logo_height",
                ),
                "news_image": self._news_value(result, "image"),
            }
            for result in results
        ]

        if not pages_data:
            return

        with get_session(self.settings.database_url) as session:
            page_repository = PageRepository(session)
            link_repository = LinkRepository(session)
            image_repository = ImageRepository(session)

            pages = page_repository.bulk_create(pages_data)
            links_data: list[dict[str, Any]] = []
            images_data: list[dict[str, Any]] = []

            for page, result in zip(pages, results, strict=True):
                links_data.extend(
                    {
                        "crawl_id": crawl_id,
                        "source_url": link["source_url"],
                        "target_url": link["target_url"],
                        "anchor_text": link["anchor_text"],
                        "rel": link["rel"],
                        "is_internal": link["is_internal"],
                    }
                    for link in result.get("links", [])
                )
                images_data.extend(
                    {
                        "page_id": page.id,
                        "src": image["src"],
                        "alt": image["alt"],
                        "title": image["title"],
                        "width": image["width"],
                        "height": image["height"],
                        "missing_alt": image["missing_alt"],
                    }
                    for image in result.get("images", [])
                )

            if links_data:
                link_repository.bulk_create(links_data)
            if images_data:
                image_repository.bulk_create(images_data)
        logger.info("crawl_results_persisted", crawl_id=crawl_id, total=len(results))

    def _primary_news_item(self, result: dict[str, Any]) -> dict[str, Any] | None:
        return next(
            (
                item
                for item in result.get("seo", {}).get("schema_items", [])
                if item.get("type") == "NewsArticle"
            ),
            None,
        )

    def _news_value(self, result: dict[str, Any], field_name: str) -> Any:
        news_item = self._primary_news_item(result)
        return news_item.get(field_name) if news_item else None

    def _news_schema_types(self, result: dict[str, Any]) -> str | None:
        schema_types = result.get("seo", {}).get("schema_types", [])
        return ", ".join(schema_types) if schema_types else None

    def _news_missing_fields(self, result: dict[str, Any]) -> str | None:
        news_item = self._primary_news_item(result)
        if not news_item:
            return None
        missing_fields = news_item.get("missing_fields", [])
        return ", ".join(missing_fields) if missing_fields else None

    def _inlinks_count(
        self,
        results: list[dict[str, Any]],
        crawled_urls: set[str],
    ) -> dict[str, int]:
        counts = {url: 0 for url in crawled_urls}
        for result in results:
            for link in result.get("links", []):
                target_url = link["target_url"]
                if link["is_internal"] and target_url in crawled_urls:
                    counts[target_url] = counts.get(target_url, 0) + 1
        return counts

    async def _worker(
        self,
        queue: asyncio.Queue[tuple[str, int]],
        base_domain: str,
    ) -> None:
        while True:
            url, depth = await queue.get()
            try:
                await self._process_url(url, depth, base_domain, queue)
            finally:
                queue.task_done()

    async def _process_url(
        self,
        url: str,
        depth: int,
        base_domain: str,
        queue: asyncio.Queue[tuple[str, int]],
    ) -> None:
        if not await self._claim_url(url):
            return

        if not await self.robots_cache.is_allowed(url, self.settings.user_agent):
            await self._store_result(self._robots_result(url, depth), queue)
            return

        result = await self.fetcher.fetch(url)
        result["depth"] = depth
        self._enrich_result(result)
        await self._store_result(result, queue)

        if depth < self.settings.max_depth and self._is_html_result(result):
            await self._enqueue_links(
                result.get("links", []), depth + 1, base_domain, queue
            )

    def _enrich_result(self, result: dict[str, Any]) -> None:
        if not self._is_html_result(result):
            result["seo"] = {}
            result["links"] = []
            result["images"] = []
            return

        html = result["html"]
        url = result["url"]
        result["seo"] = self.seo_parser.parse(html, url)
        result["links"] = self.link_parser.parse(html, url)
        result["images"] = self.image_parser.parse(html, url)

    async def _claim_url(self, url: str) -> bool:
        async with self._lock:
            if (
                url in self.visited_urls
                or len(self.visited_urls) >= self.settings.max_urls
            ):
                return False
            self.visited_urls.add(url)
            return True

    async def _store_result(
        self,
        result: dict[str, Any],
        queue: asyncio.Queue[tuple[str, int]],
    ) -> None:
        async with self._lock:
            self.results.append(result)
            processed = len(self.results)

        if processed % 10 == 0:
            logger.info(
                "crawl_progress",
                processed=processed,
                queued=queue.qsize(),
                max_urls=self.settings.max_urls,
            )

        if self.progress_callback:
            self.progress_callback(processed, self.settings.max_urls)

    async def _enqueue_links(
        self,
        links: list[dict[str, Any]],
        depth: int,
        base_domain: str,
        queue: asyncio.Queue[tuple[str, int]],
    ) -> None:
        for link in links:
            normalized_url = link["target_url"]
            if await self._can_enqueue(normalized_url, base_domain):
                await queue.put((normalized_url, depth))

    async def _can_enqueue(self, url: str, base_domain: str) -> bool:
        if not is_valid_url(url) or not is_internal_url(url, base_domain):
            return False

        async with self._lock:
            if url in self.seen_urls or len(self.seen_urls) >= self.settings.max_urls:
                return False
            self.seen_urls.add(url)
            return True

    def _is_html_result(self, result: dict[str, Any]) -> bool:
        content_type = result["content_type"] or ""
        return result["status_http"] == 200 and "text/html" in content_type.lower()

    def _robots_result(self, url: str, depth: int) -> dict[str, Any]:
        logger.info("robots_disallowed", url=url)
        return {
            "url": url,
            "status_http": None,
            "content_type": None,
            "html": "",
            "response_time_ms": 0,
            "size_bytes": 0,
            "redirect_url": None,
            "error": "blocked_by_robots",
            "depth": depth,
        }
