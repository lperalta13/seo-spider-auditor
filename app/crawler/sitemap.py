from __future__ import annotations

import gzip
from typing import Any
from urllib.parse import urljoin
import xml.etree.ElementTree as ET

import aiohttp

from app.settings import CrawlerSettings

SITEMAP_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
NEWS_NS = {"news": "http://www.google.com/schemas/sitemap-news/0.9"}


class SitemapReader:
    def __init__(self, settings: CrawlerSettings | None = None) -> None:
        self.settings = settings or CrawlerSettings()
        self.max_depth = 5

    async def read(
        self,
        url: str | None,
        base_url: str | None = None,
    ) -> list[dict[str, Any]]:
        if url:
            return await self._read_many([url])
        if base_url:
            return await self.discover(base_url)
        raise ValueError("read() requires a sitemap URL or base_url for discovery.")

    async def discover(self, base_url: str) -> list[dict[str, Any]]:
        candidates = [
            urljoin(base_url.rstrip("/") + "/", "sitemap.xml"),
            urljoin(base_url.rstrip("/") + "/", "sitemap_index.xml"),
        ]
        return await self._read_many(candidates)

    async def _read_many(self, sitemap_urls: list[str]) -> list[dict[str, Any]]:
        visited: set[str] = set()
        entries: list[dict[str, Any]] = []

        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=self.settings.request_timeout_s),
            headers={"User-Agent": self.settings.user_agent, "Accept-Language": "pt-BR"},
        ) as session:
            for sitemap_url in sitemap_urls:
                entries.extend(
                    await self._read_recursive(session, sitemap_url, visited, depth=0)
                )

        unique: dict[str, dict[str, Any]] = {}
        for entry in entries:
            unique.setdefault(entry["url"], entry)
        return list(unique.values())

    async def _read_recursive(
        self,
        session: aiohttp.ClientSession,
        sitemap_url: str,
        visited: set[str],
        depth: int,
    ) -> list[dict[str, Any]]:
        if depth > self.max_depth or sitemap_url in visited:
            return []
        visited.add(sitemap_url)

        xml_text = await self._fetch_xml(session, sitemap_url)
        if xml_text is None:
            return []

        root = ET.fromstring(xml_text)
        tag_name = self._tag_name(root.tag)
        if tag_name == "sitemapindex":
            return await self._read_index(session, root, visited, depth)
        if tag_name == "urlset":
            return self._read_urlset(root)
        return []

    async def _read_index(
        self,
        session: aiohttp.ClientSession,
        root: ET.Element,
        visited: set[str],
        depth: int,
    ) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for node in root.findall("sm:sitemap", SITEMAP_NS):
            location = self._text(node.find("sm:loc", SITEMAP_NS))
            if location:
                entries.extend(
                    await self._read_recursive(session, location, visited, depth + 1)
                )
        return entries

    def _read_urlset(self, root: ET.Element) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for node in root.findall("sm:url", SITEMAP_NS):
            location = self._text(node.find("sm:loc", SITEMAP_NS))
            if not location:
                continue

            publication = node.find("news:news/news:publication", NEWS_NS)
            entries.append(
                {
                    "url": location,
                    "lastmod": self._text(node.find("sm:lastmod", SITEMAP_NS)),
                    "changefreq": self._text(node.find("sm:changefreq", SITEMAP_NS)),
                    "priority": self._priority(node.find("sm:priority", SITEMAP_NS)),
                    "news:title": self._text(node.find("news:news/news:title", NEWS_NS)),
                    "news:publication_date": self._text(
                        node.find("news:news/news:publication_date", NEWS_NS)
                    ),
                    "news:publication_name": self._text(
                        publication.find("news:name", NEWS_NS)
                        if publication is not None
                        else None
                    ),
                }
            )
        return entries

    async def _fetch_xml(
        self,
        session: aiohttp.ClientSession,
        sitemap_url: str,
    ) -> str | None:
        try:
            async with session.get(sitemap_url, max_redirects=5) as response:
                if response.status >= 400:
                    return None
                body = await response.read()
        except (aiohttp.ClientError, TimeoutError):
            return None

        if sitemap_url.endswith(".gz") or body[:2] == b"\x1f\x8b":
            body = gzip.decompress(body)
        return body.decode("utf-8", errors="replace")

    def _priority(self, node: ET.Element | None) -> float | None:
        value = self._text(node)
        if value is None:
            return None
        try:
            return float(value)
        except ValueError:
            return None

    def _text(self, node: ET.Element | None) -> str | None:
        if node is None or node.text is None:
            return None
        value = node.text.strip()
        return value or None

    def _tag_name(self, tag: str) -> str:
        return tag.split("}", 1)[1] if "}" in tag else tag
