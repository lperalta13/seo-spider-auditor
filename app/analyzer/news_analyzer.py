from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.storage.database import get_session
from app.storage.models import Image, Issue, IssueSeverity, Page, SitemapEntry
from app.storage.repositories import (
    ImageRepository,
    IssueRepository,
    PageRepository,
    SitemapRepository,
)


@dataclass(frozen=True)
class NewsIssueDefinition:
    severity: IssueSeverity
    description: str


NEWS_ISSUE_DEFINITIONS: dict[str, NewsIssueDefinition] = {
    "news_missing_schema": NewsIssueDefinition(
        IssueSeverity.CRITICAL,
        "Pagina indexavel sem nenhum bloco JSON-LD.",
    ),
    "news_missing_date_published": NewsIssueDefinition(
        IssueSeverity.CRITICAL,
        "NewsArticle sem datePublished.",
    ),
    "news_date_format_invalid": NewsIssueDefinition(
        IssueSeverity.CRITICAL,
        "datePublished nao esta em formato ISO 8601.",
    ),
    "news_missing_author": NewsIssueDefinition(
        IssueSeverity.CRITICAL,
        "NewsArticle sem author.name.",
    ),
    "news_missing_publisher": NewsIssueDefinition(
        IssueSeverity.CRITICAL,
        "NewsArticle sem publisher.name.",
    ),
    "news_sitemap_missing_date": NewsIssueDefinition(
        IssueSeverity.CRITICAL,
        "URL em sitemap de noticias sem news:publication_date.",
    ),
    "news_missing_image": NewsIssueDefinition(
        IssueSeverity.WARNING,
        "NewsArticle sem campo image.",
    ),
    "news_image_too_small": NewsIssueDefinition(
        IssueSeverity.WARNING,
        "Imagem principal menor que 1200px de largura.",
    ),
    "news_title_too_long": NewsIssueDefinition(
        IssueSeverity.WARNING,
        "Headline acima de 110 caracteres.",
    ),
    "news_date_modified_missing": NewsIssueDefinition(
        IssueSeverity.WARNING,
        "NewsArticle sem dateModified.",
    ),
    "discover_missing_large_image": NewsIssueDefinition(
        IssueSeverity.WARNING,
        "Pagina sem imagem com largura minima de 1200px.",
    ),
    "news_missing_og_article": NewsIssueDefinition(
        IssueSeverity.INFO,
        'Pagina de artigo sem og:type="article".',
    ),
    "news_publisher_center_logo": NewsIssueDefinition(
        IssueSeverity.INFO,
        "Publisher logo ausente ou fora da recomendacao 60x600.",
    ),
}


class NewsAnalyzer:
    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url

    def analyze(self, crawl_id: int) -> list[Issue]:
        with get_session(self.database_url) as session:
            pages = PageRepository(session).get_by_crawl_id(crawl_id)
            images = ImageRepository(session).get_by_page_ids([page.id for page in pages])
            sitemap_entries = SitemapRepository(session).get_by_crawl_id(crawl_id)

            issue_rows = self._build_issues(crawl_id, pages, images, sitemap_entries)
            issue_repository = IssueRepository(session)
            issue_repository.delete_by_types(crawl_id, list(NEWS_ISSUE_DEFINITIONS))
            return issue_repository.bulk_create(issue_rows)

    def _build_issues(
        self,
        crawl_id: int,
        pages: list[Page],
        images: list[Image],
        sitemap_entries: list[SitemapEntry],
    ) -> list[dict]:
        images_by_page = self._images_by_page(images)
        issue_rows: list[dict] = []

        for page in pages:
            if not self._eligible_page(page):
                continue
            issue_rows.extend(self._page_issues(crawl_id, page, images_by_page.get(page.id, [])))

        issue_rows.extend(self._sitemap_news_issues(crawl_id, sitemap_entries))
        return issue_rows

    def _page_issues(self, crawl_id: int, page: Page, images: list[Image]) -> list[dict]:
        issues: list[dict] = []
        if not page.has_schema_org:
            issues.append(self._issue_row(crawl_id, page.id, "news_missing_schema", page.url))
        elif self._is_news_article(page):
            published = self._clean(page.news_date_published)
            if not published:
                issues.append(self._issue_row(crawl_id, page.id, "news_missing_date_published", page.url))
            elif not self._is_iso8601(published):
                issues.append(
                    self._issue_row(crawl_id, page.id, "news_date_format_invalid", published)
                )

            if not self._clean(page.news_author):
                issues.append(self._issue_row(crawl_id, page.id, "news_missing_author", page.url))
            if not self._clean(page.news_publisher):
                issues.append(self._issue_row(crawl_id, page.id, "news_missing_publisher", page.url))

            main_width = self._main_image_width(page, images)
            if not self._clean(page.news_image):
                issues.append(self._issue_row(crawl_id, page.id, "news_missing_image", page.url))
            elif main_width is not None and main_width < 1200:
                issues.append(
                    self._issue_row(crawl_id, page.id, "news_image_too_small", f"{main_width}px")
                )

            headline = self._clean(page.news_headline)
            if headline and len(headline) > 110:
                issues.append(
                    self._issue_row(
                        crawl_id,
                        page.id,
                        "news_title_too_long",
                        f"{len(headline)} caracteres",
                    )
                )

            if not self._clean(page.news_date_modified):
                issues.append(
                    self._issue_row(crawl_id, page.id, "news_date_modified_missing", page.url)
                )
            if self._clean(page.og_type) != "article":
                issues.append(self._issue_row(crawl_id, page.id, "news_missing_og_article", page.url))
            if not self._publisher_logo_ok(page):
                issues.append(
                    self._issue_row(
                        crawl_id,
                        page.id,
                        "news_publisher_center_logo",
                        page.news_publisher_logo or page.url,
                    )
                )

        if not self._has_large_image(images):
            issues.append(self._issue_row(crawl_id, page.id, "discover_missing_large_image", page.url))

        return issues

    def _sitemap_news_issues(
        self,
        crawl_id: int,
        sitemap_entries: list[SitemapEntry],
    ) -> list[dict]:
        issues: list[dict] = []
        for entry in sitemap_entries:
            if entry.news_title and not self._clean(entry.news_publication_date):
                issues.append(
                    self._issue_row(
                        crawl_id,
                        entry.page_id,
                        "news_sitemap_missing_date",
                        entry.url,
                    )
                )
        return issues

    def _eligible_page(self, page: Page) -> bool:
        return (
            page.indexable is True
            and page.status_http == 200
            and bool(page.content_type)
            and "text/html" in page.content_type.lower()
        )

    def _is_news_article(self, page: Page) -> bool:
        return "NewsArticle" in self._split_csv(page.news_schema_types)

    def _split_csv(self, value: str | None) -> list[str]:
        cleaned = self._clean(value)
        return cleaned.split(", ") if cleaned else []

    def _clean(self, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.split())
        return normalized or None

    def _issue_row(
        self,
        crawl_id: int,
        page_id: int | None,
        issue_type: str,
        details: str,
    ) -> dict:
        definition = NEWS_ISSUE_DEFINITIONS[issue_type]
        return {
            "page_id": page_id,
            "crawl_id": crawl_id,
            "tipo": issue_type,
            "severidade": definition.severity,
            "descricao": f"{definition.description} {details}".strip(),
        }

    def _images_by_page(self, images: list[Image]) -> dict[int, list[Image]]:
        grouped: dict[int, list[Image]] = {}
        for image in images:
            grouped.setdefault(image.page_id, []).append(image)
        return grouped

    def _main_image_width(self, page: Page, images: list[Image]) -> int | None:
        news_image = self._clean(page.news_image)
        if news_image:
            for image in images:
                if image.src == news_image:
                    return image.width
        widths = [image.width for image in images if image.width is not None]
        return max(widths) if widths else None

    def _has_large_image(self, images: list[Image]) -> bool:
        return any((image.width or 0) >= 1200 for image in images)

    def _publisher_logo_ok(self, page: Page) -> bool:
        return (
            self._clean(page.news_publisher_logo) is not None
            and page.news_publisher_logo_height == 60
            and page.news_publisher_logo_width == 600
        )

    def _is_iso8601(self, value: str) -> bool:
        candidate = value.replace("Z", "+00:00")
        try:
            datetime.fromisoformat(candidate)
        except ValueError:
            return False
        return "T" in value
