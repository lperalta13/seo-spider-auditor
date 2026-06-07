from __future__ import annotations

from bs4 import BeautifulSoup

from app.crawler.url_utils import normalize_url


class ImageParser:
    def parse(self, html: str, page_url: str) -> list[dict]:
        soup = BeautifulSoup(html, "lxml")
        images: list[dict] = []

        for tag in soup.find_all("img"):
            src = tag.get("src")
            if not src:
                continue

            alt = self._attribute(tag, "alt")
            images.append(
                {
                    "src": normalize_url(src, page_url),
                    "alt": alt,
                    "title": self._attribute(tag, "title"),
                    "width": self._int_attribute(tag, "width"),
                    "height": self._int_attribute(tag, "height"),
                    "missing_alt": alt is None or alt == "",
                }
            )

        return images

    def _attribute(self, tag, attribute: str) -> str | None:
        value = tag.get(attribute)
        if value is None:
            return None
        normalized = " ".join(str(value).split())
        return normalized

    def _int_attribute(self, tag, attribute: str) -> int | None:
        value = tag.get(attribute)
        if value is None:
            return None
        stripped = str(value).strip()
        return int(stripped) if stripped.isdigit() else None
