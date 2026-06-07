from __future__ import annotations

from bs4 import BeautifulSoup

from app.crawler.url_utils import extract_domain, is_internal_url, is_valid_url, normalize_url

_IGNORED_PREFIXES = ("#", "javascript:", "mailto:", "tel:")


class LinkParser:
    def parse(self, html: str, base_url: str) -> list[dict]:
        soup = BeautifulSoup(html, "lxml")
        base_domain = extract_domain(base_url)
        links: list[dict] = []

        for tag in soup.find_all("a"):
            href = tag.get("href")
            if not href or self._should_ignore(href):
                continue

            target_url = normalize_url(href, base_url)
            if not is_valid_url(target_url):
                continue

            rel = self._rel(tag.get("rel"))
            links.append(
                {
                    "source_url": base_url,
                    "target_url": target_url,
                    "anchor_text": self._anchor_text(tag),
                    "rel": rel,
                    "is_internal": is_internal_url(target_url, base_domain),
                }
            )

        return links

    def _should_ignore(self, href: str) -> bool:
        normalized_href = href.strip().lower()
        return normalized_href == "" or normalized_href.startswith(_IGNORED_PREFIXES)

    def _anchor_text(self, tag) -> str | None:
        text = " ".join(tag.get_text(separator=" ", strip=True).split())
        return text or None

    def _rel(self, rel_value) -> str | None:
        if rel_value is None:
            return None
        if isinstance(rel_value, list):
            joined = " ".join(rel_value)
            return joined or None
        return str(rel_value) or None
