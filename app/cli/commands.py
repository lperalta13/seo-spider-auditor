import asyncio
import json
import logging
import os
import sys
from typing import Annotated

from rich.progress import BarColumn, Progress, TextColumn, TimeElapsedColumn
import structlog
import typer

from app.analyzer.news_analyzer import NewsAnalyzer
from app.analyzer.seo_analyzer import SEOAnalyzer
from app.crawler.engine import CrawlEngine
from app.crawler.sitemap import SitemapReader
from app.reports.excel_report import ExcelReport
from app.reports.executive_report import ExecutiveReport
from app.storage.database import get_session, init_db
from app.storage.models import CrawlStatus
from app.storage.repositories import (
    CrawlRepository,
    ImageRepository,
    IssueRepository,
    LinkRepository,
    PageRepository,
    SitemapRepository,
)
from app.settings import CrawlerSettings

APP_VERSION = "0.1.0"

app = typer.Typer(
    help="SEO Spider Pro: auditoria SEO tecnica via linha de comando.",
    no_args_is_help=True,
)


def _configure_logging() -> None:
    log_level_name = os.getenv("LOG_LEVEL", "WARNING").upper()
    log_level = getattr(logging, log_level_name, logging.WARNING)

    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )


_configure_logging()
logger = structlog.get_logger(__name__)


@app.command()
def crawl(
    url: Annotated[str, typer.Argument(help="URL inicial para o crawl.")],
    max_urls: Annotated[
        int,
        typer.Option("--max-urls", min=1, help="Limite maximo de URLs."),
    ] = 10000,
    depth: Annotated[
        int,
        typer.Option("--depth", min=0, help="Profundidade maxima do crawl."),
    ] = 10,
    concurrency: Annotated[
        int,
        typer.Option("--concurrency", min=1, help="Numero de workers."),
    ] = 10,
    sitemap: Annotated[
        str | None,
        typer.Option("--sitemap", help="URL de sitemap especifica para leitura."),
    ] = None,
    news: Annotated[
        bool,
        typer.Option("--news", help="Ativa a analise Google News e Discover."),
    ] = False,
) -> None:
    settings = CrawlerSettings(
        max_urls=max_urls,
        max_depth=depth,
        max_concurrent_requests=concurrency,
    )
    logger.info(
        "crawl_requested",
        url=url,
        max_urls=max_urls,
        depth=depth,
        concurrency=concurrency,
        sitemap=sitemap,
        news=news,
    )

    try:
        crawl_id, results, issues_count, sitemap_count = asyncio.run(
            _execute_crawl(url, settings, sitemap, news)
        )
    except Exception as exc:
        logger.error("crawl_failed", url=url, error=str(exc))
        typer.echo(f"Erro ao executar crawl: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"Crawl finalizado: {len(results)} URLs processadas. "
        f"crawl_id={crawl_id} issues={issues_count} sitemap_urls={sitemap_count}"
    )
    for result in results[:10]:
        status = result["status_http"] if result["status_http"] is not None else "-"
        typer.echo(f"{status} depth={result.get('depth', 0)} {result['url']}")


async def _execute_crawl(
    url: str,
    settings: CrawlerSettings,
    sitemap_url: str | None = None,
    news: bool = False,
) -> tuple[int, list[dict], int, int]:
    init_db(settings.database_url)
    crawl_id = _create_crawl(url, settings, news)

    with Progress(
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        TimeElapsedColumn(),
    ) as progress:
        task_id = progress.add_task("Crawling", total=settings.max_urls)

        def update_progress(processed: int, _: int) -> None:
            progress.update(task_id, completed=processed)

        engine = CrawlEngine(settings=settings, progress_callback=update_progress)
        try:
            results = await engine.crawl_and_persist(url, crawl_id)
            sitemap_count = await _load_sitemap_entries(
                crawl_id=crawl_id,
                base_url=url,
                settings=settings,
                sitemap_url=sitemap_url,
            )
            issues = await SEOAnalyzer(settings.database_url).analyze_async(crawl_id)
            news_issues = NewsAnalyzer(settings.database_url).analyze(crawl_id) if news else []
            issues_count = len(issues) + len(news_issues)
        except Exception:
            _update_crawl_error(crawl_id)
            raise

        _finish_crawl(crawl_id, len(results))
        progress.update(task_id, completed=len(results))
        return crawl_id, results, issues_count, sitemap_count


@app.command()
def report(
    crawl_id: Annotated[int, typer.Argument(help="ID do crawl.")],
    format: Annotated[
        str,
        typer.Option("--format", help="Formato do relatorio."),
    ] = "excel",
    output: Annotated[
        str,
        typer.Option("--output", help="Diretorio ou arquivo de saida."),
    ] = "exports/",
) -> None:
    logger.info("report_requested", crawl_id=crawl_id)
    normalized_format = format.lower()
    if normalized_format not in {"excel", "markdown", "html"}:
        typer.echo(
            "Formato nao suportado. Use --format excel, markdown ou html.",
            err=True,
        )
        raise typer.Exit(code=1)

    init_db()
    try:
        if normalized_format == "excel":
            report_path = ExcelReport().generate(crawl_id, output)
            report_label = "Excel"
        else:
            report_path = ExecutiveReport().generate(crawl_id, output, normalized_format)
            report_label = normalized_format.upper()
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Relatorio {report_label} gerado: {report_path}")


@app.command()
def status(
    crawl_id: Annotated[int, typer.Argument(help="ID do crawl.")],
) -> None:
    logger.info("status_requested", crawl_id=crawl_id)
    init_db()
    with get_session() as session:
        crawl = CrawlRepository(session).get_by_id(crawl_id)
        if crawl is None:
            typer.echo(f"Crawl {crawl_id} nao encontrado.")
            raise typer.Exit(code=1)

        page_repository = PageRepository(session)
        link_repository = LinkRepository(session)
        image_repository = ImageRepository(session)
        sitemap_repository = SitemapRepository(session)

        pages = page_repository.get_by_crawl_id(crawl_id)
        pages_count = len(pages)
        page_ids = [page.id for page in pages]
        issue_counts = IssueRepository(session).count_by_severity(crawl_id)
        link_counts = link_repository.count_by_internal(crawl_id)
        images_missing_alt = image_repository.count_missing_alt(page_ids)
        deepest_page = page_repository.get_deepest_page(crawl_id)
        sitemap_total = sitemap_repository.count_by_crawl_id(crawl_id)
        sitemap_not_crawled = sitemap_repository.count_not_crawled(crawl_id)

    finished_at = crawl.finished_at.isoformat() if crawl.finished_at else "-"
    typer.echo(
        f"crawl_id={crawl.id} status={crawl.status.value} url_base={crawl.url_base} "
        f"total_urls={crawl.total_urls} pages={pages_count} finished_at={finished_at} "
        f"config_json={crawl.config_json}"
    )
    typer.echo(
        "issues_by_severity "
        f"critical={issue_counts.get('critical', 0)} "
        f"warning={issue_counts.get('warning', 0)} "
        f"info={issue_counts.get('info', 0)}"
    )
    deepest_url = deepest_page.url if deepest_page else "-"
    deepest_depth = deepest_page.crawl_depth if deepest_page else "-"
    typer.echo(
        "link_and_image_summary "
        f"internal_links={link_counts.get(True, 0)} "
        f"external_links={link_counts.get(False, 0)} "
        f"images_missing_alt={images_missing_alt} "
        f"deepest_page={deepest_url} "
        f"deepest_depth={deepest_depth}"
    )
    typer.echo(
        "sitemap_summary "
        f"urls_in_sitemap={sitemap_total} "
        f"urls_crawled={pages_count} "
        f"urls_in_sitemap_not_crawled={sitemap_not_crawled}"
    )


@app.command()
def version() -> None:
    logger.info("version_requested", version=APP_VERSION)
    typer.echo(APP_VERSION)


def _create_crawl(url: str, settings: CrawlerSettings, news: bool = False) -> int:
    config_json = json.dumps(
        {
            "max_urls": settings.max_urls,
            "max_depth": settings.max_depth,
            "max_concurrent_requests": settings.max_concurrent_requests,
            "request_delay_ms": settings.request_delay_ms,
            "news": news,
        }
    )
    with get_session(settings.database_url) as session:
        crawl = CrawlRepository(session).create(
            url_base=url,
            status=CrawlStatus.RUNNING,
            total_urls=0,
            config_json=config_json,
        )
        return crawl.id


async def _load_sitemap_entries(
    crawl_id: int,
    base_url: str,
    settings: CrawlerSettings,
    sitemap_url: str | None,
) -> int:
    reader = SitemapReader(settings)
    entries = await reader.read(sitemap_url, base_url=base_url)

    with get_session(settings.database_url) as session:
        page_repository = PageRepository(session)
        sitemap_repository = SitemapRepository(session)
        pages_by_url = {
            page.url: page for page in page_repository.get_by_crawl_id(crawl_id)
        }
        sitemap_urls = {entry["url"] for entry in entries}
        page_repository.mark_sitemap_urls(crawl_id, sitemap_urls)
        sitemap_repository.replace_entries(
            crawl_id,
            [
                {
                    "crawl_id": crawl_id,
                    "page_id": (
                        pages_by_url.get(entry["url"]).id
                        if entry["url"] in pages_by_url
                        else None
                    ),
                    "url": entry["url"],
                    "lastmod": entry.get("lastmod"),
                    "changefreq": entry.get("changefreq"),
                    "priority": entry.get("priority"),
                    "news_title": entry.get("news:title"),
                    "news_publication_date": entry.get("news:publication_date"),
                    "news_publication_name": entry.get("news:publication_name"),
                }
                for entry in entries
            ],
        )
    return len(entries)


def _finish_crawl(crawl_id: int, total_urls: int) -> None:
    with get_session() as session:
        CrawlRepository(session).finish(crawl_id, total_urls, CrawlStatus.DONE)


def _update_crawl_error(crawl_id: int) -> None:
    with get_session() as session:
        CrawlRepository(session).update_status(crawl_id, CrawlStatus.ERROR)
