from app.storage.database import get_engine, get_session, init_db
from app.storage.models import Base, CrawlStatus, IssueSeverity
from app.storage.repositories import (
    CrawlRepository,
    ImageRepository,
    IssueRepository,
    LinkRepository,
    PageRepository,
)

DATABASE_URL = "sqlite+pysqlite:///:memory:"


def setup_function() -> None:
    init_db(DATABASE_URL)
    Base.metadata.drop_all(bind=get_engine(DATABASE_URL))
    Base.metadata.create_all(bind=get_engine(DATABASE_URL))


def test_repositories_crud_flow() -> None:
    with get_session(DATABASE_URL) as session:
        crawl_repo = CrawlRepository(session)
        page_repo = PageRepository(session)
        issue_repo = IssueRepository(session)
        link_repo = LinkRepository(session)
        image_repo = ImageRepository(session)

        crawl = crawl_repo.create(
            url_base="https://example.com",
            status=CrawlStatus.RUNNING,
            total_urls=0,
            config_json='{"max_urls": 5}',
        )
        page = page_repo.create(
            crawl_id=crawl.id,
            url="https://example.com",
            status_http=200,
            response_time_ms=123,
            size_bytes=4567,
            crawl_depth=0,
        )
        issue = issue_repo.create(
            page_id=page.id,
            crawl_id=crawl.id,
            tipo="missing_title",
            severidade=IssueSeverity.WARNING,
            descricao="Title ausente",
        )
        links = link_repo.bulk_create(
            [
                {
                    "crawl_id": crawl.id,
                    "source_url": "https://example.com",
                    "target_url": "https://example.com/about",
                    "anchor_text": "About",
                    "rel": None,
                    "is_internal": True,
                }
            ]
        )
        images = image_repo.bulk_create(
            [
                {
                    "page_id": page.id,
                    "src": "https://example.com/image.jpg",
                    "alt": None,
                    "title": None,
                    "width": 1200,
                    "height": 630,
                    "missing_alt": True,
                }
            ]
        )

        crawl_repo.update_status(crawl.id, CrawlStatus.ERROR)
        crawl_repo.finish(crawl.id, total_urls=1, status=CrawlStatus.DONE)

        assert crawl_repo.get_by_id(crawl.id).status == CrawlStatus.DONE
        assert page_repo.get_by_url(crawl.id, page.url).id == page.id
        assert len(page_repo.get_by_crawl_id(crawl.id)) == 1
        assert issue_repo.get_by_crawl_id(crawl.id)[0].id == issue.id
        assert issue_repo.get_by_page_id(page.id)[0].tipo == "missing_title"
        assert link_repo.get_by_crawl_id(crawl.id)[0].id == links[0].id
        assert image_repo.get_by_page_id(page.id)[0].id == images[0].id
