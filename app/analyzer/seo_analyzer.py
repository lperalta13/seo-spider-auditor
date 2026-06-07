from __future__ import annotations

import asyncio
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Awaitable, Callable

from app.analyzer.rules import SEORules
from app.crawler.fetcher import Fetcher
from app.crawler.url_utils import normalize_url
from app.storage.database import get_session
from app.storage.models import Image, Issue, IssueSeverity, Link, Page, SitemapEntry
from app.storage.repositories import (
    ImageRepository,
    IssueRepository,
    LinkRepository,
    PageRepository,
    SitemapRepository,
)


@dataclass(frozen=True)
class IssueDefinition:
    severity: IssueSeverity
    description: str


ISSUE_DEFINITIONS: dict[str, IssueDefinition] = {
    "title_missing": IssueDefinition(
        IssueSeverity.CRITICAL,
        "Pagina sem title.",
    ),
    "h1_missing": IssueDefinition(
        IssueSeverity.CRITICAL,
        "Pagina sem H1.",
    ),
    "canonical_self_referencing_wrong": IssueDefinition(
        IssueSeverity.CRITICAL,
        "Canonical aponta para URL diferente da propria pagina.",
    ),
    "status_4xx": IssueDefinition(
        IssueSeverity.CRITICAL,
        "Pagina retornou status HTTP 4xx.",
    ),
    "status_5xx": IssueDefinition(
        IssueSeverity.CRITICAL,
        "Pagina retornou status HTTP 5xx.",
    ),
    "noindex_in_sitemap": IssueDefinition(
        IssueSeverity.CRITICAL,
        "Pagina com noindex presente no sitemap.",
    ),
    "url_in_sitemap_not_crawled": IssueDefinition(
        IssueSeverity.WARNING,
        "URL presente no sitemap, mas ausente do crawl.",
    ),
    "url_not_in_sitemap": IssueDefinition(
        IssueSeverity.WARNING,
        "Pagina rastreada e indexavel ausente do sitemap.",
    ),
    "orphan_page_confirmed": IssueDefinition(
        IssueSeverity.WARNING,
        "Pagina sem inlinks internos e ausente do sitemap.",
    ),
    "title_duplicate": IssueDefinition(
        IssueSeverity.WARNING,
        "Title duplicado em duas ou mais paginas.",
    ),
    "title_too_short": IssueDefinition(
        IssueSeverity.WARNING,
        "Title abaixo do limite minimo configurado.",
    ),
    "title_too_long": IssueDefinition(
        IssueSeverity.WARNING,
        "Title acima do limite maximo configurado.",
    ),
    "description_missing": IssueDefinition(
        IssueSeverity.WARNING,
        "Pagina sem meta description.",
    ),
    "description_duplicate": IssueDefinition(
        IssueSeverity.WARNING,
        "Meta description duplicada em duas ou mais paginas.",
    ),
    "description_too_short": IssueDefinition(
        IssueSeverity.WARNING,
        "Meta description abaixo do limite minimo configurado.",
    ),
    "description_too_long": IssueDefinition(
        IssueSeverity.WARNING,
        "Meta description acima do limite maximo configurado.",
    ),
    "h1_multiple": IssueDefinition(
        IssueSeverity.WARNING,
        "Pagina com mais de um H1.",
    ),
    "canonical_missing": IssueDefinition(
        IssueSeverity.WARNING,
        "Pagina sem canonical.",
    ),
    "redirect_chain": IssueDefinition(
        IssueSeverity.WARNING,
        "Redirecionamento em cadeia com 3 ou mais saltos.",
    ),
    "page_not_indexable": IssueDefinition(
        IssueSeverity.INFO,
        "Pagina marcada como noindex sem outros problemas.",
    ),
    "image_missing_alt": IssueDefinition(
        IssueSeverity.INFO,
        "Pagina com imagem sem atributo alt.",
    ),
    "orphan_page": IssueDefinition(
        IssueSeverity.WARNING,
        "Pagina rastreada sem inlinks internos.",
    ),
    "broken_internal_link": IssueDefinition(
        IssueSeverity.WARNING,
        "Pagina contem link interno quebrado.",
    ),
    "broken_external_link": IssueDefinition(
        IssueSeverity.WARNING,
        "Pagina contem link externo quebrado.",
    ),
    "anchor_text_empty": IssueDefinition(
        IssueSeverity.WARNING,
        "Pagina contem link interno sem texto ancora.",
    ),
    "high_crawl_depth": IssueDefinition(
        IssueSeverity.INFO,
        "Pagina com crawl depth alto.",
    ),
}

ExternalStatusChecker = Callable[[str], Awaitable[int | None]]


class SEOAnalyzer:
    def __init__(
        self,
        database_url: str | None = None,
        rules: SEORules | None = None,
        external_status_checker: ExternalStatusChecker | None = None,
        fetcher: Fetcher | None = None,
    ) -> None:
        self.database_url = database_url
        self.rules = rules or SEORules()
        self.fetcher = fetcher or Fetcher()
        self.external_status_checker = (
            external_status_checker or self._default_external_status_checker
        )

    def analyze(self, crawl_id: int) -> list[Issue]:
        return asyncio.run(self.analyze_async(crawl_id))

    async def analyze_async(self, crawl_id: int) -> list[Issue]:
        with get_session(self.database_url) as session:
            pages = PageRepository(session).get_by_crawl_id(crawl_id)
            page_ids = [page.id for page in pages]
            images = ImageRepository(session).get_by_page_ids(page_ids)
            links = LinkRepository(session).get_by_crawl_id(crawl_id)
            sitemap_entries = SitemapRepository(session).get_by_crawl_id(crawl_id)
            external_statuses = await self._external_statuses(links)
            issues_data = self._build_issues(
                crawl_id,
                pages,
                images,
                links,
                sitemap_entries,
                external_statuses,
            )

            issue_repository = IssueRepository(session)
            issue_repository.delete_by_crawl_id(crawl_id)
            return issue_repository.bulk_create(issues_data)

    def _build_issues(
        self,
        crawl_id: int,
        pages: list[Page],
        images: list[Image],
        links: list[Link],
        sitemap_entries: list[SitemapEntry],
        external_statuses: dict[str, int | None],
    ) -> list[dict]:
        issues_by_page = self._issues_by_page(
            crawl_id,
            pages,
            images,
            links,
            sitemap_entries,
            external_statuses,
        )
        issue_rows: list[dict] = []

        for page in pages:
            page_issues = issues_by_page.get(page.id, [])
            if self._should_add_page_not_indexable(page, page_issues):
                page_issues.append(
                    self._issue_row(
                        crawl_id,
                        page.id,
                        "page_not_indexable",
                        "Meta robots contem noindex.",
                    )
                )
            issue_rows.extend(page_issues)

        issue_rows.extend(self._sitemap_only_url_issues(crawl_id, sitemap_entries))
        return issue_rows

    def _issues_by_page(
        self,
        crawl_id: int,
        pages: list[Page],
        images: list[Image],
        links: list[Link],
        sitemap_entries: list[SitemapEntry],
        external_statuses: dict[str, int | None],
    ) -> dict[int, list[dict]]:
        issues_by_page: dict[int, list[dict]] = defaultdict(list)
        titles = self._duplicate_map(pages, "title")
        descriptions = self._duplicate_map(pages, "meta_description")
        images_by_page = self._images_by_page(images)
        pages_by_url = {page.url: page for page in pages}
        links_by_source = self._links_by_source(links)
        sitemap_urls = {entry.url for entry in sitemap_entries}
        start_url = min(pages, key=lambda page: (page.crawl_depth or 0, page.id)).url if pages else None

        for page in pages:
            issues = issues_by_page[page.id]
            issues.extend(self._status_issues(crawl_id, page))
            issues.extend(self._title_issues(crawl_id, page, titles))
            issues.extend(self._description_issues(crawl_id, page, descriptions))
            issues.extend(self._heading_issues(crawl_id, page))
            issues.extend(self._canonical_issues(crawl_id, page))
            issues.extend(self._redirect_issues(crawl_id, page, pages_by_url))
            issues.extend(self._sitemap_issues(crawl_id, page, sitemap_urls))
            issues.extend(self._image_issues(crawl_id, page, images_by_page.get(page.id, [])))
            issues.extend(self._link_issues(
                crawl_id,
                page,
                links_by_source.get(page.url, []),
                pages_by_url,
                external_statuses,
                start_url,
                sitemap_urls,
            ))
            issues.extend(self._crawl_depth_issues(crawl_id, page))

        return issues_by_page

    def _status_issues(self, crawl_id: int, page: Page) -> list[dict]:
        status = page.status_http
        if status is None:
            return []
        if 400 <= status <= 499:
            return [self._issue_row(crawl_id, page.id, "status_4xx", f"Status HTTP {status}.")]
        if 500 <= status <= 599:
            return [self._issue_row(crawl_id, page.id, "status_5xx", f"Status HTTP {status}.")]
        return []

    def _title_issues(
        self,
        crawl_id: int,
        page: Page,
        duplicates: dict[str, int],
    ) -> list[dict]:
        title = self._clean(page.title)
        if not title:
            return [self._issue_row(crawl_id, page.id, "title_missing", "Title ausente.")]

        issues: list[dict] = []
        if duplicates.get(title, 0) > 1:
            issues.append(
                self._issue_row(crawl_id, page.id, "title_duplicate", f"Title duplicado: {title}")
            )
        title_length = page.title_length or len(title)
        if title_length < self.rules.title_min_length:
            issues.append(
                self._issue_row(
                    crawl_id,
                    page.id,
                    "title_too_short",
                    f"Title com {title_length} caracteres; minimo {self.rules.title_min_length}.",
                )
            )
        if title_length > self.rules.title_max_length:
            issues.append(
                self._issue_row(
                    crawl_id,
                    page.id,
                    "title_too_long",
                    f"Title com {title_length} caracteres; maximo {self.rules.title_max_length}.",
                )
            )
        return issues

    def _description_issues(
        self,
        crawl_id: int,
        page: Page,
        duplicates: dict[str, int],
    ) -> list[dict]:
        description = self._clean(page.meta_description)
        if not description:
            return [
                self._issue_row(
                    crawl_id,
                    page.id,
                    "description_missing",
                    "Meta description ausente.",
                )
            ]

        issues: list[dict] = []
        if duplicates.get(description, 0) > 1:
            issues.append(
                self._issue_row(
                    crawl_id,
                    page.id,
                    "description_duplicate",
                    "Meta description duplicada.",
                )
            )
        description_length = page.meta_description_length or len(description)
        if description_length < self.rules.description_min_length:
            issues.append(
                self._issue_row(
                    crawl_id,
                    page.id,
                    "description_too_short",
                    (
                        f"Meta description com {description_length} caracteres; "
                        f"minimo {self.rules.description_min_length}."
                    ),
                )
            )
        if description_length > self.rules.description_max_length:
            issues.append(
                self._issue_row(
                    crawl_id,
                    page.id,
                    "description_too_long",
                    (
                        f"Meta description com {description_length} caracteres; "
                        f"maximo {self.rules.description_max_length}."
                    ),
                )
            )
        return issues

    def _heading_issues(self, crawl_id: int, page: Page) -> list[dict]:
        h1_count = page.h1_count or 0
        if h1_count == 0:
            return [self._issue_row(crawl_id, page.id, "h1_missing", "H1 ausente.")]
        if h1_count > 1:
            return [
                self._issue_row(
                    crawl_id,
                    page.id,
                    "h1_multiple",
                    f"Pagina possui {h1_count} H1.",
                )
            ]
        return []

    def _canonical_issues(self, crawl_id: int, page: Page) -> list[dict]:
        canonical = self._clean(page.canonical_tag)
        if not canonical:
            return [
                self._issue_row(
                    crawl_id,
                    page.id,
                    "canonical_missing",
                    "Canonical ausente.",
                )
            ]
        normalized = normalize_url(canonical, page.url)
        if normalized != page.url:
            return [
                self._issue_row(
                    crawl_id,
                    page.id,
                    "canonical_self_referencing_wrong",
                    f"Canonical aponta para {normalized}.",
                )
            ]
        return []

    def _redirect_issues(
        self,
        crawl_id: int,
        page: Page,
        pages_by_url: dict[str, Page],
    ) -> list[dict]:
        hops, final_url = self._redirect_chain(page, pages_by_url)
        if hops < 3:
            return []
        return [
            self._issue_row(
                crawl_id,
                page.id,
                "redirect_chain",
                f"Cadeia de redirecionamento com {hops} saltos ate {final_url}.",
            )
        ]

    def _image_issues(
        self,
        crawl_id: int,
        page: Page,
        images: list[Image],
    ) -> list[dict]:
        missing_alt_count = sum(1 for image in images if image.missing_alt)
        if missing_alt_count == 0:
            return []
        return [
            self._issue_row(
                crawl_id,
                page.id,
                "image_missing_alt",
                f"Pagina possui {missing_alt_count} imagem(ns) sem alt.",
            )
        ]

    def _sitemap_issues(
        self,
        crawl_id: int,
        page: Page,
        sitemap_urls: set[str],
    ) -> list[dict]:
        issues: list[dict] = []

        if self._has_noindex(page) and page.sitemap_url:
            issues.append(
                self._issue_row(
                    crawl_id,
                    page.id,
                    "noindex_in_sitemap",
                    "URL marcada como noindex continua listada no sitemap.",
                )
            )

        if self._is_indexable(page) and page.url not in sitemap_urls:
            issues.append(
                self._issue_row(
                    crawl_id,
                    page.id,
                    "url_not_in_sitemap",
                    "Pagina indexavel nao foi encontrada em nenhum sitemap.",
                )
            )

        return issues

    def _link_issues(
        self,
        crawl_id: int,
        page: Page,
        links: list[Link],
        pages_by_url: dict[str, Page],
        external_statuses: dict[str, int | None],
        start_url: str | None,
        sitemap_urls: set[str],
    ) -> list[dict]:
        issues: list[dict] = []
        is_seed_page = page.url == start_url and (page.crawl_depth or 0) == 0

        if not is_seed_page and (page.inlinks_count or 0) == 0:
            issue_type = "orphan_page"
            if sitemap_urls and page.url not in sitemap_urls:
                issue_type = "orphan_page_confirmed"
            issues.append(
                self._issue_row(
                    crawl_id,
                    page.id,
                    issue_type,
                    "Nenhuma outra pagina interna aponta para esta URL.",
                )
            )

        for link in links:
            if link.is_internal:
                anchor_text = self._clean(link.anchor_text)
                target_page = pages_by_url.get(link.target_url)
                if not anchor_text:
                    issues.append(
                        self._issue_row(
                            crawl_id,
                            page.id,
                            "anchor_text_empty",
                            f"Link para {link.target_url} sem texto ancora.",
                        )
                    )
                if target_page and self._is_4xx(target_page.status_http):
                    issues.append(
                        self._issue_row(
                            crawl_id,
                            page.id,
                            "broken_internal_link",
                            f"Link para {link.target_url} retornou {target_page.status_http}.",
                        )
                    )
                continue

            status_http = external_statuses.get(link.target_url)
            if self._is_4xx(status_http):
                issues.append(
                    self._issue_row(
                        crawl_id,
                        page.id,
                        "broken_external_link",
                        f"Link para {link.target_url} retornou {status_http}.",
                    )
                )

        return issues

    def _sitemap_only_url_issues(
        self,
        crawl_id: int,
        sitemap_entries: list[SitemapEntry],
    ) -> list[dict]:
        issues: list[dict] = []
        definition = ISSUE_DEFINITIONS["url_in_sitemap_not_crawled"]

        for entry in sitemap_entries:
            if entry.page_id is not None:
                continue
            issues.append(
                {
                    "page_id": None,
                    "crawl_id": crawl_id,
                    "tipo": "url_in_sitemap_not_crawled",
                    "severidade": definition.severity,
                    "descricao": f"{definition.description} URL: {entry.url}.",
                }
            )

        return issues

    def _crawl_depth_issues(self, crawl_id: int, page: Page) -> list[dict]:
        depth = page.crawl_depth
        if depth is None or depth <= 5:
            return []
        return [
            self._issue_row(
                crawl_id,
                page.id,
                "high_crawl_depth",
                f"Pagina encontrada na profundidade {depth}.",
            )
        ]

    def _redirect_chain(
        self,
        page: Page,
        pages_by_url: dict[str, Page],
    ) -> tuple[int, str]:
        visited: set[str] = set()
        current = page
        hops = 0
        final_url = page.url

        while current.redirect_url and current.url not in visited:
            visited.add(current.url)
            hops += 1
            final_url = current.redirect_url
            next_page = pages_by_url.get(current.redirect_url)
            if next_page is None:
                break
            current = next_page

        return hops, final_url

    def _duplicate_map(self, pages: list[Page], field_name: str) -> dict[str, int]:
        values = [value for page in pages if (value := self._clean(getattr(page, field_name)))]
        return dict(Counter(values))

    def _images_by_page(self, images: list[Image]) -> dict[int, list[Image]]:
        grouped: dict[int, list[Image]] = defaultdict(list)
        for image in images:
            grouped[image.page_id].append(image)
        return grouped

    def _links_by_source(self, links: list[Link]) -> dict[str, list[Link]]:
        grouped: dict[str, list[Link]] = defaultdict(list)
        for link in links:
            grouped[link.source_url].append(link)
        return grouped

    def _should_add_page_not_indexable(self, page: Page, issues: list[dict]) -> bool:
        return self._has_noindex(page) and not issues

    def _has_noindex(self, page: Page) -> bool:
        meta_robots = self._clean(page.meta_robots)
        return bool(meta_robots and "noindex" in meta_robots.lower())

    def _is_indexable(self, page: Page) -> bool:
        return page.indexable is True and not self._has_noindex(page)

    def _issue_row(
        self,
        crawl_id: int,
        page_id: int,
        issue_type: str,
        details: str,
    ) -> dict:
        definition = ISSUE_DEFINITIONS[issue_type]
        return {
            "page_id": page_id,
            "crawl_id": crawl_id,
            "tipo": issue_type,
            "severidade": definition.severity,
            "descricao": f"{definition.description} {details}".strip(),
        }

    def _clean(self, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.split())
        return normalized or None

    async def _external_statuses(self, links: list[Link]) -> dict[str, int | None]:
        external_targets = sorted({link.target_url for link in links if not link.is_internal})
        if not external_targets:
            return {}

        results = await asyncio.gather(
            *(self.external_status_checker(target_url) for target_url in external_targets)
        )
        return dict(zip(external_targets, results, strict=True))

    async def _default_external_status_checker(self, url: str) -> int | None:
        result = await self.fetcher.fetch_head(url)
        return result.get("status_http")

    def _is_4xx(self, status_http: int | None) -> bool:
        return status_http is not None and 400 <= status_http <= 499
