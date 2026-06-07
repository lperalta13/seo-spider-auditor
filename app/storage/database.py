from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.settings import CrawlerSettings

engine: Engine | None = None
SessionLocal: sessionmaker[Session] | None = None


def _engine_kwargs(database_url: str) -> dict[str, object]:
    if database_url.startswith("sqlite"):
        kwargs: dict[str, object] = {
            "future": True,
            "pool_pre_ping": True,
            "connect_args": {"check_same_thread": False},
        }
        if ":memory:" in database_url:
            kwargs["poolclass"] = StaticPool
        return kwargs

    return {"future": True, "pool_pre_ping": True}


def get_engine(database_url: str | None = None) -> Engine:
    global engine, SessionLocal

    resolved_url = database_url or CrawlerSettings().database_url
    if engine is None or str(engine.url) != resolved_url:
        engine = create_engine(resolved_url, **_engine_kwargs(resolved_url))
        SessionLocal = sessionmaker(
            bind=engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return engine


def init_db(database_url: str | None = None) -> None:
    from app.storage.models import Base

    resolved_url = database_url or CrawlerSettings().database_url
    current_engine = get_engine(resolved_url)
    Base.metadata.create_all(bind=current_engine)
    _ensure_sqlite_phase6_schema(current_engine)


def _ensure_sqlite_phase6_schema(current_engine: Engine) -> None:
    if current_engine.dialect.name != "sqlite":
        return

    inspector = inspect(current_engine)
    page_columns = {column["name"] for column in inspector.get_columns("pages")}
    statements: list[str] = []

    if "sitemap_url" not in page_columns:
        statements.append(
            "ALTER TABLE pages ADD COLUMN sitemap_url BOOLEAN NOT NULL DEFAULT 0"
        )
    if "og_type" not in page_columns:
        statements.append("ALTER TABLE pages ADD COLUMN og_type VARCHAR(64) NULL")
    if "news_schema_types" not in page_columns:
        statements.append("ALTER TABLE pages ADD COLUMN news_schema_types TEXT NULL")
    if "news_missing_fields" not in page_columns:
        statements.append("ALTER TABLE pages ADD COLUMN news_missing_fields TEXT NULL")
    if "news_headline" not in page_columns:
        statements.append("ALTER TABLE pages ADD COLUMN news_headline TEXT NULL")
    if "news_date_published" not in page_columns:
        statements.append(
            "ALTER TABLE pages ADD COLUMN news_date_published VARCHAR(255) NULL"
        )
    if "news_date_modified" not in page_columns:
        statements.append(
            "ALTER TABLE pages ADD COLUMN news_date_modified VARCHAR(255) NULL"
        )
    if "news_author" not in page_columns:
        statements.append("ALTER TABLE pages ADD COLUMN news_author VARCHAR(255) NULL")
    if "news_publisher" not in page_columns:
        statements.append(
            "ALTER TABLE pages ADD COLUMN news_publisher VARCHAR(255) NULL"
        )
    if "news_publisher_logo" not in page_columns:
        statements.append(
            "ALTER TABLE pages ADD COLUMN news_publisher_logo VARCHAR(2048) NULL"
        )
    if "news_publisher_logo_width" not in page_columns:
        statements.append(
            "ALTER TABLE pages ADD COLUMN news_publisher_logo_width INTEGER NULL"
        )
    if "news_publisher_logo_height" not in page_columns:
        statements.append(
            "ALTER TABLE pages ADD COLUMN news_publisher_logo_height INTEGER NULL"
        )
    if "news_image" not in page_columns:
        statements.append("ALTER TABLE pages ADD COLUMN news_image VARCHAR(2048) NULL")

    if "sitemap_entries" not in set(inspector.get_table_names()):
        statements.append(
            """
            CREATE TABLE sitemap_entries (
                id INTEGER NOT NULL PRIMARY KEY,
                crawl_id INTEGER NOT NULL,
                page_id INTEGER NULL,
                url VARCHAR(2048) NOT NULL,
                lastmod VARCHAR(255) NULL,
                changefreq VARCHAR(64) NULL,
                priority FLOAT NULL,
                news_title TEXT NULL,
                news_publication_date VARCHAR(255) NULL,
                news_publication_name VARCHAR(255) NULL,
                created_at DATETIME NOT NULL,
                FOREIGN KEY(crawl_id) REFERENCES crawls (id),
                FOREIGN KEY(page_id) REFERENCES pages (id)
            )
            """
        )

    if not statements:
        return

    with current_engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


@contextmanager
def get_session(database_url: str | None = None) -> Iterator[Session]:
    get_engine(database_url)
    session_factory = SessionLocal

    if session_factory is None:
        raise RuntimeError("Session factory not initialized.")

    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
