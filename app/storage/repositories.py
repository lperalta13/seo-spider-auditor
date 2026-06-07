from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.storage.models import Crawl, CrawlStatus, Image, Issue, Link, Page, SitemapEntry


class CrawlRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, **data) -> Crawl:
        crawl = Crawl(**data)
        self.session.add(crawl)
        self.session.flush()
        return crawl

    def get_by_id(self, crawl_id: int) -> Crawl | None:
        return self.session.get(Crawl, crawl_id)

    def update_status(self, crawl_id: int, status: CrawlStatus) -> Crawl | None:
        crawl = self.get_by_id(crawl_id)
        if crawl is None:
            return None
        crawl.status = status
        self.session.flush()
        return crawl

    def finish(self, crawl_id: int, total_urls: int, status: CrawlStatus) -> Crawl | None:
        crawl = self.get_by_id(crawl_id)
        if crawl is None:
            return None
        crawl.total_urls = total_urls
        crawl.status = status
        crawl.finished_at = datetime.utcnow()
        self.session.flush()
        return crawl


class PageRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, **data) -> Page:
        page = Page(**data)
        self.session.add(page)
        self.session.flush()
        return page

    def get_by_url(self, crawl_id: int, url: str) -> Page | None:
        stmt = select(Page).where(Page.crawl_id == crawl_id, Page.url == url)
        return self.session.scalar(stmt)

    def get_by_crawl_id(self, crawl_id: int) -> list[Page]:
        stmt = select(Page).where(Page.crawl_id == crawl_id).order_by(Page.id)
        return list(self.session.scalars(stmt))

    def bulk_create(self, pages_data: list[dict]) -> list[Page]:
        pages = [Page(**item) for item in pages_data]
        self.session.add_all(pages)
        self.session.flush()
        return pages

    def get_deepest_page(self, crawl_id: int) -> Page | None:
        stmt = (
            select(Page)
            .where(Page.crawl_id == crawl_id)
            .order_by(Page.crawl_depth.desc(), Page.id.asc())
            .limit(1)
        )
        return self.session.scalar(stmt)

    def mark_sitemap_urls(self, crawl_id: int, sitemap_urls: set[str]) -> None:
        self.session.execute(
            update(Page)
            .where(Page.crawl_id == crawl_id)
            .values(sitemap_url=False)
        )
        if sitemap_urls:
            self.session.execute(
                update(Page)
                .where(Page.crawl_id == crawl_id, Page.url.in_(sitemap_urls))
                .values(sitemap_url=True)
            )
        self.session.flush()

    def count_sitemap_urls(self, crawl_id: int) -> int:
        stmt = select(func.count(Page.id)).where(
            Page.crawl_id == crawl_id,
            Page.sitemap_url.is_(True),
        )
        return int(self.session.scalar(stmt) or 0)


class IssueRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, **data) -> Issue:
        issue = Issue(**data)
        self.session.add(issue)
        self.session.flush()
        return issue

    def bulk_create(self, issues_data: list[dict]) -> list[Issue]:
        issues = [Issue(**item) for item in issues_data]
        self.session.add_all(issues)
        self.session.flush()
        return issues

    def delete_by_crawl_id(self, crawl_id: int) -> None:
        stmt = delete(Issue).where(Issue.crawl_id == crawl_id)
        self.session.execute(stmt)
        self.session.flush()

    def delete_by_types(self, crawl_id: int, issue_types: list[str]) -> None:
        if not issue_types:
            return
        stmt = delete(Issue).where(
            Issue.crawl_id == crawl_id,
            Issue.tipo.in_(issue_types),
        )
        self.session.execute(stmt)
        self.session.flush()

    def get_by_crawl_id(self, crawl_id: int) -> list[Issue]:
        stmt = select(Issue).where(Issue.crawl_id == crawl_id).order_by(Issue.id)
        return list(self.session.scalars(stmt))

    def get_by_page_id(self, page_id: int) -> list[Issue]:
        stmt = select(Issue).where(Issue.page_id == page_id).order_by(Issue.id)
        return list(self.session.scalars(stmt))

    def count_by_severity(self, crawl_id: int) -> dict[str, int]:
        stmt = (
            select(Issue.severidade, func.count(Issue.id))
            .where(Issue.crawl_id == crawl_id)
            .group_by(Issue.severidade)
        )
        return {severity.value: total for severity, total in self.session.execute(stmt)}


class LinkRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def bulk_create(self, links_data: list[dict]) -> list[Link]:
        links = [Link(**item) for item in links_data]
        self.session.add_all(links)
        self.session.flush()
        return links

    def get_by_crawl_id(self, crawl_id: int) -> list[Link]:
        stmt = select(Link).where(Link.crawl_id == crawl_id).order_by(Link.id)
        return list(self.session.scalars(stmt))

    def count_by_internal(self, crawl_id: int) -> dict[bool, int]:
        stmt = (
            select(Link.is_internal, func.count(Link.id))
            .where(Link.crawl_id == crawl_id)
            .group_by(Link.is_internal)
        )
        return {is_internal: total for is_internal, total in self.session.execute(stmt)}


class SitemapRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def replace_entries(self, crawl_id: int, entries_data: list[dict]) -> list[SitemapEntry]:
        self.session.execute(delete(SitemapEntry).where(SitemapEntry.crawl_id == crawl_id))
        entries = [SitemapEntry(**item) for item in entries_data]
        self.session.add_all(entries)
        self.session.flush()
        return entries

    def get_by_crawl_id(self, crawl_id: int) -> list[SitemapEntry]:
        stmt = select(SitemapEntry).where(SitemapEntry.crawl_id == crawl_id).order_by(
            SitemapEntry.id
        )
        return list(self.session.scalars(stmt))

    def count_by_crawl_id(self, crawl_id: int) -> int:
        stmt = select(func.count(SitemapEntry.id)).where(SitemapEntry.crawl_id == crawl_id)
        return int(self.session.scalar(stmt) or 0)

    def count_not_crawled(self, crawl_id: int) -> int:
        stmt = select(func.count(SitemapEntry.id)).where(
            SitemapEntry.crawl_id == crawl_id,
            SitemapEntry.page_id.is_(None),
        )
        return int(self.session.scalar(stmt) or 0)


class ImageRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def bulk_create(self, images_data: list[dict]) -> list[Image]:
        images = [Image(**item) for item in images_data]
        self.session.add_all(images)
        self.session.flush()
        return images

    def get_by_page_id(self, page_id: int) -> list[Image]:
        stmt = select(Image).where(Image.page_id == page_id).order_by(Image.id)
        return list(self.session.scalars(stmt))

    def get_by_page_ids(self, page_ids: list[int]) -> list[Image]:
        if not page_ids:
            return []
        stmt = select(Image).where(Image.page_id.in_(page_ids)).order_by(Image.id)
        return list(self.session.scalars(stmt))

    def count_missing_alt(self, page_ids: list[int]) -> int:
        if not page_ids:
            return 0
        stmt = select(func.count(Image.id)).where(
            Image.page_id.in_(page_ids),
            Image.missing_alt.is_(True),
        )
        return int(self.session.scalar(stmt) or 0)
