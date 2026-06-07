from __future__ import annotations

import json
from collections.abc import Iterable

from bs4 import BeautifulSoup

NEWS_REQUIRED_FIELDS = (
    "headline",
    "datePublished",
    "dateModified",
    "author.name",
    "publisher.name",
    "publisher.logo",
    "image",
)


class SchemaParser:
    def parse(self, html: str) -> list[dict]:
        soup = BeautifulSoup(html, "lxml")
        items: list[dict] = []

        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            raw_content = script.string or script.get_text(strip=True)
            if not raw_content:
                continue
            try:
                payload = json.loads(raw_content)
            except json.JSONDecodeError:
                continue
            items.extend(self._extract_items(payload))

        return items

    def _extract_items(self, value: object) -> list[dict]:
        items: list[dict] = []
        if isinstance(value, list):
            for item in value:
                items.extend(self._extract_items(item))
            return items

        if not isinstance(value, dict):
            return items

        if "@graph" in value:
            items.extend(self._extract_items(value["@graph"]))

        raw_types = self._normalize_types(value.get("@type"))
        if raw_types:
            primary_type = raw_types[0]
            found_fields = self._found_fields(value)
            required_fields = NEWS_REQUIRED_FIELDS if self._is_news_type(raw_types) else ()
            items.append(
                {
                    "type": primary_type,
                    "all_types": raw_types,
                    "fields_found": found_fields,
                    "missing_fields": [
                        field for field in required_fields if field not in found_fields
                    ],
                    "headline": self._string(value.get("headline")),
                    "date_published": self._string(value.get("datePublished")),
                    "date_modified": self._string(value.get("dateModified")),
                    "author_name": self._author_name(value.get("author")),
                    "publisher_name": self._publisher_name(value.get("publisher")),
                    "publisher_logo": self._publisher_logo_url(value.get("publisher")),
                    "publisher_logo_width": self._publisher_logo_dimension(
                        value.get("publisher"),
                        "width",
                    ),
                    "publisher_logo_height": self._publisher_logo_dimension(
                        value.get("publisher"),
                        "height",
                    ),
                    "image": self._image_url(value.get("image")),
                }
            )
        return items

    def _found_fields(self, value: dict) -> list[str]:
        found = self._flatten_fields(value)
        for field in NEWS_REQUIRED_FIELDS:
            if self._field_exists(value, field):
                found.add(field)
        return sorted(found)

    def _flatten_fields(self, value: object, prefix: str = "") -> set[str]:
        found: set[str] = set()
        if isinstance(value, dict):
            for key, nested in value.items():
                if key.startswith("@"):
                    continue
                field_name = f"{prefix}.{key}" if prefix else key
                if self._has_value(nested):
                    found.add(field_name)
                found.update(self._flatten_fields(nested, field_name))
        elif isinstance(value, list):
            for item in value:
                found.update(self._flatten_fields(item, prefix))
        return found

    def _has_value(self, value: object) -> bool:
        if value is None:
            return False
        if isinstance(value, str):
            return bool(value.strip())
        if isinstance(value, list):
            return bool(value)
        return True

    def _field_exists(self, value: dict, dotted_path: str) -> bool:
        current: object = value
        for part in dotted_path.split("."):
            if isinstance(current, list):
                current = current[0] if current else None
            if not isinstance(current, dict):
                return False
            current = current.get(part)
            if current is None:
                return False
        if isinstance(current, str):
            return bool(current.strip())
        if isinstance(current, list):
            return bool(current)
        return True

    def _normalize_types(self, raw_types: object) -> list[str]:
        if isinstance(raw_types, str):
            normalized = raw_types.strip()
            return [normalized] if normalized else []
        if isinstance(raw_types, list):
            return [item.strip() for item in raw_types if isinstance(item, str) and item.strip()]
        return []

    def _is_news_type(self, raw_types: Iterable[str]) -> bool:
        return any(schema_type == "NewsArticle" for schema_type in raw_types)

    def _string(self, value: object) -> str | None:
        if not isinstance(value, str):
            return None
        normalized = " ".join(value.split())
        return normalized or None

    def _author_name(self, author: object) -> str | None:
        if isinstance(author, dict):
            return self._string(author.get("name"))
        if isinstance(author, list):
            names = [
                self._author_name(item)
                for item in author
                if isinstance(item, (dict, list, str))
            ]
            filtered = [name for name in names if name]
            return ", ".join(filtered) if filtered else None
        return self._string(author)

    def _publisher_name(self, publisher: object) -> str | None:
        if isinstance(publisher, dict):
            return self._string(publisher.get("name"))
        return None

    def _publisher_logo(self, publisher: object) -> dict | None:
        if not isinstance(publisher, dict):
            return None
        logo = publisher.get("logo")
        if isinstance(logo, dict):
            return logo
        if isinstance(logo, list):
            return next((item for item in logo if isinstance(item, dict)), None)
        if isinstance(logo, str):
            return {"url": logo}
        return None

    def _publisher_logo_url(self, publisher: object) -> str | None:
        logo = self._publisher_logo(publisher)
        if logo is None:
            return None
        return self._string(logo.get("url") or logo.get("@id"))

    def _publisher_logo_dimension(
        self,
        publisher: object,
        field_name: str,
    ) -> int | None:
        logo = self._publisher_logo(publisher)
        if logo is None:
            return None
        raw_value = logo.get(field_name)
        try:
            return int(raw_value) if raw_value is not None else None
        except (TypeError, ValueError):
            return None

    def _image_url(self, image: object) -> str | None:
        if isinstance(image, str):
            return self._string(image)
        if isinstance(image, list):
            for item in image:
                url = self._image_url(item)
                if url:
                    return url
            return None
        if isinstance(image, dict):
            return self._string(image.get("url") or image.get("@id"))
        return None
