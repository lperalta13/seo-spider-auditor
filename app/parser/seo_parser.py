from __future__ import annotations

import json
from collections.abc import Iterable

from bs4 import BeautifulSoup

from app.crawler.url_utils import normalize_url
from app.parser.schema_parser import SchemaParser


class SEOParser:
    def __init__(self, schema_parser: SchemaParser | None = None) -> None:
        self.schema_parser = schema_parser or SchemaParser()

    def parse(self, html: str, url: str) -> dict:
        soup = BeautifulSoup(html, "lxml")

        title = self._text_or_none(soup.title)
        meta_description = self._meta_content(soup, "description")
        canonical = self._canonical(soup, url)
        h1_tags = soup.find_all("h1")
        h2_tags = soup.find_all("h2")
        meta_robots = self._meta_content(soup, "robots")
        lang = self._lang(soup)
        schema_types = self._schema_types(soup)
        schema_items = self.schema_parser.parse(html)

        return {
            "title": title,
            "title_length": len(title) if title else 0,
            "meta_description": meta_description,
            "meta_description_length": (
                len(meta_description) if meta_description else 0
            ),
            "canonical": canonical,
            "h1": self._text_or_none(h1_tags[0]) if h1_tags else None,
            "h1_count": len(h1_tags),
            "h2_count": len(h2_tags),
            "meta_robots": meta_robots,
            "lang": lang,
            "indexable": self._is_indexable(meta_robots),
            "og_title": self._open_graph(soup, "title"),
            "og_description": self._open_graph(soup, "description"),
            "og_image": self._open_graph(soup, "image"),
            "og_type": self._open_graph(soup, "type"),
            "schema_types": schema_types,
            "schema_items": schema_items,
        }

    def _meta_content(self, soup: BeautifulSoup, name: str) -> str | None:
        tag = soup.find("meta", attrs={"name": lambda value: value and value.lower() == name})
        return self._attribute_or_none(tag, "content")

    def _open_graph(self, soup: BeautifulSoup, property_name: str) -> str | None:
        property_value = f"og:{property_name}"
        tag = soup.find(
            "meta",
            attrs={"property": lambda value: value and value.lower() == property_value},
        )
        return self._attribute_or_none(tag, "content")

    def _canonical(self, soup: BeautifulSoup, url: str) -> str | None:
        tag = soup.find(
            "link",
            attrs={"rel": lambda value: value and "canonical" in self._rel_values(value)},
        )
        href = self._attribute_or_none(tag, "href")
        return normalize_url(href, url) if href else None

    def _lang(self, soup: BeautifulSoup) -> str | None:
        html_tag = soup.find("html")
        return self._attribute_or_none(html_tag, "lang")

    def _schema_types(self, soup: BeautifulSoup) -> list[str]:
        schema_types: list[str] = []
        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            raw_content = script.string or script.get_text(strip=True)
            if not raw_content:
                continue
            try:
                data = json.loads(raw_content)
            except json.JSONDecodeError:
                continue
            schema_types.extend(self._extract_types(data))
        return schema_types

    def _extract_types(self, value: object) -> list[str]:
        found: list[str] = []
        if isinstance(value, dict):
            for key, nested in value.items():
                if key == "@type":
                    found.extend(self._normalize_types(nested))
                else:
                    found.extend(self._extract_types(nested))
        elif isinstance(value, list):
            for item in value:
                found.extend(self._extract_types(item))
        return found

    def _normalize_types(self, value: object) -> list[str]:
        if isinstance(value, str):
            return [value]
        if isinstance(value, list):
            return [item for item in value if isinstance(item, str)]
        return []

    def _is_indexable(self, meta_robots: str | None) -> bool:
        return not meta_robots or "noindex" not in meta_robots.lower()

    def _text_or_none(self, tag) -> str | None:
        if tag is None:
            return None
        text = " ".join(tag.get_text(separator=" ", strip=True).split())
        return text or None

    def _attribute_or_none(self, tag, attribute: str) -> str | None:
        if tag is None:
            return None
        value = tag.get(attribute)
        if value is None:
            return None
        if isinstance(value, str):
            normalized = " ".join(value.split())
            return normalized or None
        return None

    def _rel_values(self, rel: str | Iterable[str]) -> list[str]:
        if isinstance(rel, str):
            return rel.lower().split()
        return [value.lower() for value in rel]
