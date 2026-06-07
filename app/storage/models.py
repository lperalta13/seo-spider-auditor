from __future__ import annotations

from datetime import datetime
from enum import Enum

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SqlEnum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class CrawlStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"


class IssueSeverity(str, Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"


class Crawl(Base):
    __tablename__ = "crawls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    url_base: Mapped[str] = mapped_column(String(2048), nullable=False)
    status: Mapped[CrawlStatus] = mapped_column(
        SqlEnum(
            CrawlStatus,
            name="crawl_status",
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
        ),
        nullable=False,
        default=CrawlStatus.PENDING,
    )
    total_urls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    config_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    pages: Mapped[list["Page"]] = relationship(back_populates="crawl")
    issues: Mapped[list["Issue"]] = relationship(back_populates="crawl")
    links: Mapped[list["Link"]] = relationship(back_populates="crawl")


class Page(Base):
    __tablename__ = "pages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    crawl_id: Mapped[int] = mapped_column(ForeignKey("crawls.id"), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    url_canonica: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    status_http: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redirect_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    title_length: Mapped[int | None] = mapped_column(Integer, nullable=True)
    meta_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta_description_length: Mapped[int | None] = mapped_column(Integer, nullable=True)
    h1: Mapped[str | None] = mapped_column(Text, nullable=True)
    h1_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    h2_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    canonical_tag: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    meta_robots: Mapped[str | None] = mapped_column(String(255), nullable=True)
    indexable: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    crawl_depth: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_time_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    inlinks_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    outlinks_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sitemap_url: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_schema_org: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    og_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    news_schema_types: Mapped[str | None] = mapped_column(Text, nullable=True)
    news_missing_fields: Mapped[str | None] = mapped_column(Text, nullable=True)
    news_headline: Mapped[str | None] = mapped_column(Text, nullable=True)
    news_date_published: Mapped[str | None] = mapped_column(String(255), nullable=True)
    news_date_modified: Mapped[str | None] = mapped_column(String(255), nullable=True)
    news_author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    news_publisher: Mapped[str | None] = mapped_column(String(255), nullable=True)
    news_publisher_logo: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    news_publisher_logo_width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    news_publisher_logo_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    news_image: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )

    crawl: Mapped["Crawl"] = relationship(back_populates="pages")
    issues: Mapped[list["Issue"]] = relationship(back_populates="page")
    images: Mapped[list["Image"]] = relationship(back_populates="page")
    sitemap_entries: Mapped[list["SitemapEntry"]] = relationship(back_populates="page")


class Issue(Base):
    __tablename__ = "issues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    page_id: Mapped[int | None] = mapped_column(ForeignKey("pages.id"), nullable=True)
    crawl_id: Mapped[int] = mapped_column(ForeignKey("crawls.id"), nullable=False)
    tipo: Mapped[str] = mapped_column(String(255), nullable=False)
    severidade: Mapped[IssueSeverity] = mapped_column(
        SqlEnum(
            IssueSeverity,
            name="issue_severity",
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
        ),
        nullable=False,
    )
    descricao: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )

    page: Mapped["Page | None"] = relationship(back_populates="issues")
    crawl: Mapped["Crawl"] = relationship(back_populates="issues")


class Link(Base):
    __tablename__ = "links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    crawl_id: Mapped[int] = mapped_column(ForeignKey("crawls.id"), nullable=False)
    source_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    target_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    anchor_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    rel: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_internal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    crawl: Mapped["Crawl"] = relationship(back_populates="links")


class SitemapEntry(Base):
    __tablename__ = "sitemap_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    crawl_id: Mapped[int] = mapped_column(ForeignKey("crawls.id"), nullable=False)
    page_id: Mapped[int | None] = mapped_column(ForeignKey("pages.id"), nullable=True)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    lastmod: Mapped[str | None] = mapped_column(String(255), nullable=True)
    changefreq: Mapped[str | None] = mapped_column(String(64), nullable=True)
    priority: Mapped[float | None] = mapped_column(Float, nullable=True)
    news_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    news_publication_date: Mapped[str | None] = mapped_column(String(255), nullable=True)
    news_publication_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )

    crawl: Mapped["Crawl"] = relationship()
    page: Mapped["Page | None"] = relationship(back_populates="sitemap_entries")


class Image(Base):
    __tablename__ = "images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("pages.id"), nullable=False)
    src: Mapped[str] = mapped_column(String(2048), nullable=False)
    alt: Mapped[str | None] = mapped_column(Text, nullable=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    missing_alt: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    page: Mapped["Page"] = relationship(back_populates="images")
