from typer.testing import CliRunner

from app.cli.commands import APP_VERSION, app

runner = CliRunner()


def test_help_command() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "crawl" in result.output
    assert "report" in result.output
    assert "status" in result.output
    assert "version" in result.output


def test_version_command() -> None:
    result = runner.invoke(app, ["version"])

    assert result.exit_code == 0
    assert APP_VERSION in result.output


def test_crawl_command(monkeypatch) -> None:
    async def fake_execute_crawl(url, settings, sitemap=None, news=False):
        return (
            42,
            [
                {
                    "url": url,
                    "status_http": 200,
                    "depth": 0,
                }
            ],
            3,
            2,
        )

    monkeypatch.setattr("app.cli.commands._execute_crawl", fake_execute_crawl)

    result = runner.invoke(
        app,
        ["crawl", "https://example.com", "--max-urls", "5", "--depth", "2"],
    )

    assert result.exit_code == 0
    assert (
        "Crawl finalizado: 1 URLs processadas. crawl_id=42 issues=3 sitemap_urls=2"
        in result.output
    )
    assert "200 depth=0 https://example.com" in result.output


def test_crawl_command_with_news_flag(monkeypatch) -> None:
    captured = {}

    async def fake_execute_crawl(url, settings, sitemap=None, news=False):
        captured["news"] = news
        return (7, [{"url": url, "status_http": 200, "depth": 0}], 4, 1)

    monkeypatch.setattr("app.cli.commands._execute_crawl", fake_execute_crawl)

    result = runner.invoke(app, ["crawl", "https://example.com", "--news"])

    assert result.exit_code == 0
    assert captured["news"] is True


def test_report_command_excel(monkeypatch, tmp_path) -> None:
    output_file = tmp_path / "report.xlsx"

    class FakeExcelReport:
        def generate(self, crawl_id, output):
            assert crawl_id == 1
            assert output == str(output_file)
            output_file.write_text("fake")
            return output_file

    monkeypatch.setattr("app.cli.commands.ExcelReport", FakeExcelReport)

    result = runner.invoke(
        app,
        ["report", "1", "--format", "excel", "--output", str(output_file)],
    )

    assert result.exit_code == 0
    assert f"Relatorio Excel gerado: {output_file}" in result.output


def test_report_command_markdown(monkeypatch, tmp_path) -> None:
    output_file = tmp_path / "report.md"

    class FakeExecutiveReport:
        def generate(self, crawl_id, output, format):
            assert crawl_id == 1
            assert output == str(output_file)
            assert format == "markdown"
            output_file.write_text("fake")
            return output_file

    monkeypatch.setattr("app.cli.commands.ExecutiveReport", FakeExecutiveReport)

    result = runner.invoke(
        app,
        ["report", "1", "--format", "markdown", "--output", str(output_file)],
    )

    assert result.exit_code == 0
    assert f"Relatorio MARKDOWN gerado: {output_file}" in result.output


def test_report_command_html(monkeypatch, tmp_path) -> None:
    output_file = tmp_path / "report.html"

    class FakeExecutiveReport:
        def generate(self, crawl_id, output, format):
            assert crawl_id == 1
            assert output == str(output_file)
            assert format == "html"
            output_file.write_text("fake")
            return output_file

    monkeypatch.setattr("app.cli.commands.ExecutiveReport", FakeExecutiveReport)

    result = runner.invoke(
        app,
        ["report", "1", "--format", "html", "--output", str(output_file)],
    )

    assert result.exit_code == 0
    assert f"Relatorio HTML gerado: {output_file}" in result.output


def test_report_command_invalid_format() -> None:
    result = runner.invoke(app, ["report", "1", "--format", "pdf"])

    assert result.exit_code == 1
    assert "Formato nao suportado. Use --format excel, markdown ou html." in result.output


def test_status_command(monkeypatch, tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path / 'cli.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)

    from app.storage.database import get_session, init_db
    from app.storage.models import CrawlStatus, IssueSeverity
    from app.storage.repositories import (
        CrawlRepository,
        ImageRepository,
        IssueRepository,
        LinkRepository,
        PageRepository,
        SitemapRepository,
    )

    init_db(database_url)
    with get_session(database_url) as session:
        crawl = CrawlRepository(session).create(
            url_base="https://example.com",
            status=CrawlStatus.DONE,
            total_urls=2,
            config_json="{}",
        )
        first_page = PageRepository(session).create(
            crawl_id=crawl.id,
            url="https://example.com",
            status_http=200,
            crawl_depth=0,
        )
        second_page = PageRepository(session).create(
            crawl_id=crawl.id,
            url="https://example.com/deep",
            status_http=200,
            crawl_depth=6,
        )
        LinkRepository(session).bulk_create(
            [
                {
                    "crawl_id": crawl.id,
                    "source_url": "https://example.com",
                    "target_url": "https://example.com/deep",
                    "anchor_text": "Deep",
                    "rel": None,
                    "is_internal": True,
                },
                {
                    "crawl_id": crawl.id,
                    "source_url": "https://example.com",
                    "target_url": "https://external.test",
                    "anchor_text": "External",
                    "rel": None,
                    "is_internal": False,
                },
            ]
        )
        ImageRepository(session).bulk_create(
            [
                {
                    "page_id": first_page.id,
                    "src": "https://example.com/image.jpg",
                    "alt": None,
                    "title": None,
                    "width": 1200,
                    "height": 630,
                    "missing_alt": True,
                }
            ]
        )
        IssueRepository(session).bulk_create(
            [
                {
                    "page_id": None,
                    "crawl_id": crawl.id,
                    "tipo": "status_4xx",
                    "severidade": IssueSeverity.CRITICAL,
                    "descricao": "critico",
                },
                {
                    "page_id": None,
                    "crawl_id": crawl.id,
                    "tipo": "title_too_short",
                    "severidade": IssueSeverity.WARNING,
                    "descricao": "alerta",
                },
                {
                    "page_id": None,
                    "crawl_id": crawl.id,
                    "tipo": "image_missing_alt",
                    "severidade": IssueSeverity.INFO,
                    "descricao": "info",
                },
            ]
        )
        SitemapRepository(session).replace_entries(
            crawl.id,
            [
                {
                    "crawl_id": crawl.id,
                    "page_id": first_page.id,
                    "url": first_page.url,
                },
                {
                    "crawl_id": crawl.id,
                    "page_id": None,
                    "url": "https://example.com/unseen",
                },
            ],
        )

    result = runner.invoke(app, ["status", str(crawl.id)])

    assert result.exit_code == 0
    assert f"crawl_id={crawl.id}" in result.output
    assert "status=done" in result.output
    assert "url_base=https://example.com" in result.output
    assert "config_json={}" in result.output
    assert "issues_by_severity critical=1 warning=1 info=1" in result.output
    assert "link_and_image_summary internal_links=1 external_links=1" in result.output
    assert "images_missing_alt=1" in result.output
    assert f"deepest_page={second_page.url}" in result.output
    assert "deepest_depth=6" in result.output
    assert (
        "sitemap_summary urls_in_sitemap=2 urls_crawled=2 urls_in_sitemap_not_crawled=1"
        in result.output
    )
