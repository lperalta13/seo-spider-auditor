from __future__ import annotations

from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from app.storage.database import get_session
from app.storage.models import Crawl, Issue, Page, SitemapEntry
from app.storage.repositories import (
    CrawlRepository,
    ImageRepository,
    IssueRepository,
    LinkRepository,
    PageRepository,
    SitemapRepository,
)

HEADER_FILL = PatternFill(fill_type="solid", fgColor="1F3864")
HEADER_FONT = Font(color="FFFFFF", bold=True)
SEVERITY_FILLS = {
    "critical": PatternFill(fill_type="solid", fgColor="FFCCCC"),
    "warning": PatternFill(fill_type="solid", fgColor="FFF2CC"),
    "info": PatternFill(fill_type="solid", fgColor="DEEAF1"),
}
SHEET_ORDER = [
    "Overview",
    "URLs",
    "Issues",
    "Titles",
    "Descriptions",
    "H1",
    "Canonicals",
    "Links",
    "Images",
    "Google News",
    "Sitemap",
]


class ExcelReport:
    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url

    def generate(self, crawl_id: int, output_path: str | Path) -> Path:
        report_data = _load_report_data(crawl_id, self.database_url)
        workbook = Workbook()
        workbook.remove(workbook.active)

        _add_sheet(workbook, "Overview", report_data["overview"])
        _add_sheet(workbook, "URLs", report_data["urls"])
        _add_sheet(workbook, "Issues", report_data["issues"], severity_key="Severity")
        _add_sheet(workbook, "Titles", report_data["titles"], severity_key="Severity")
        _add_sheet(
            workbook,
            "Descriptions",
            report_data["descriptions"],
            severity_key="Severity",
        )
        _add_sheet(workbook, "H1", report_data["h1"], severity_key="Severity")
        _add_sheet(
            workbook,
            "Canonicals",
            report_data["canonicals"],
            severity_key="Severity",
        )
        _add_sheet(workbook, "Links", report_data["links"])
        _add_sheet(workbook, "Images", report_data["images"])
        _add_sheet(workbook, "Google News", report_data["google_news"])
        _add_sheet(workbook, "Sitemap", report_data["sitemap"])

        base_path = Path(output_path)
        if base_path.suffix.lower() == ".xlsx":
            target_path = base_path
            target_path.parent.mkdir(parents=True, exist_ok=True)
        else:
            base_path.mkdir(parents=True, exist_ok=True)
            target_path = base_path / f"crawl_{crawl_id}_report.xlsx"

        workbook.save(target_path)
        return target_path


def _load_report_data(
    crawl_id: int, database_url: str | None
) -> dict[str, list[dict[str, object]]]:
    with get_session(database_url) as session:
        crawl = CrawlRepository(session).get_by_id(crawl_id)
        if crawl is None:
            raise ValueError(f"Crawl {crawl_id} nao encontrado.")

        pages = PageRepository(session).get_by_crawl_id(crawl_id)
        issues = IssueRepository(session).get_by_crawl_id(crawl_id)
        links = LinkRepository(session).get_by_crawl_id(crawl_id)
        sitemap_entries = SitemapRepository(session).get_by_crawl_id(crawl_id)
        page_ids = [page.id for page in pages]
        images = ImageRepository(session).get_by_page_ids(page_ids)

    page_by_id = {page.id: page for page in pages}
    page_by_url = {page.url: page for page in pages}
    issues_by_page = _group_issues_by_page(issues)

    return {
        "overview": _build_overview_rows(crawl, pages, issues),
        "urls": _build_urls_rows(pages),
        "issues": _build_issues_rows(issues, page_by_id),
        "titles": _build_titles_rows(pages, issues_by_page),
        "descriptions": _build_descriptions_rows(pages, issues_by_page),
        "h1": _build_h1_rows(pages, issues_by_page),
        "canonicals": _build_canonical_rows(pages, issues_by_page),
        "links": _build_links_rows(links, page_by_url),
        "images": _build_images_rows(images, page_by_id),
        "google_news": _build_google_news_rows(pages, issues_by_page),
        "sitemap": _build_sitemap_rows(sitemap_entries, pages, page_by_url),
    }


def _build_overview_rows(
    crawl: Crawl, pages: list[Page], issues: list[Issue]
) -> list[dict[str, object]]:
    counts = Counter(issue.severidade.value for issue in issues)
    score = max(
        0,
        100
        - (
            counts.get("critical", 0) * 10
            + counts.get("warning", 0) * 3
            + counts.get("info", 0)
        ),
    )
    top_issue_types = Counter(issue.tipo for issue in issues).most_common(5)
    duration = "-"
    if crawl.finished_at is not None:
        duration = str(crawl.finished_at - crawl.created_at)

    rows = [
        {"Metric": "SEO Score", "Value": score},
        {"Metric": "Total URLs Crawled", "Value": len(pages)},
        {
            "Metric": "Indexable URLs",
            "Value": sum(1 for page in pages if page.indexable is True),
        },
        {
            "Metric": "Non-Indexable URLs",
            "Value": sum(1 for page in pages if page.indexable is False),
        },
        {"Metric": "Critical Issues", "Value": counts.get("critical", 0)},
        {"Metric": "Warning Issues", "Value": counts.get("warning", 0)},
        {"Metric": "Info Issues", "Value": counts.get("info", 0)},
        {
            "Metric": "Crawl Date",
            "Value": crawl.created_at.isoformat(sep=" ", timespec="seconds"),
        },
        {"Metric": "Crawl Duration", "Value": duration},
    ]
    rows.extend(
        {
            "Metric": f"Top Issue {index}: {issue_type}",
            "Value": total,
        }
        for index, (issue_type, total) in enumerate(top_issue_types, start=1)
    )
    return rows


def _build_urls_rows(pages: list[Page]) -> list[dict[str, object]]:
    return [
        {
            "URL": page.url,
            "Status HTTP": page.status_http,
            "Title": page.title,
            "Title Length": page.title_length,
            "Meta Description": page.meta_description,
            "Meta Desc Length": page.meta_description_length,
            "H1": page.h1,
            "Canonical": page.canonical_tag,
            "Meta Robots": page.meta_robots,
            "Indexable": _yes_no(page.indexable),
            "Crawl Depth": page.crawl_depth,
            "Inlinks": page.inlinks_count,
            "Outlinks": page.outlinks_count,
            "Response Time (ms)": page.response_time_ms,
            "Size (KB)": _kb(page.size_bytes),
        }
        for page in pages
    ]


def _build_issues_rows(
    issues: list[Issue], page_by_id: dict[int, Page]
) -> list[dict[str, object]]:
    return [
        {
            "URL": (
                page_by_id[issue.page_id].url if issue.page_id in page_by_id else None
            ),
            "Type": issue.tipo,
            "Severity": issue.severidade.value,
            "Description": issue.descricao,
        }
        for issue in issues
    ]


def _build_titles_rows(
    pages: list[Page], issues_by_page: dict[int, list[Issue]]
) -> list[dict[str, object]]:
    duplicate_values = _duplicate_values(pages, "title")
    return _build_issue_detail_rows(
        pages,
        issues_by_page,
        ("title_",),
        lambda page, issue, severity: {
            "URL": page.url,
            "Title": page.title,
            "Length": page.title_length,
            "Duplicate": _yes_no(bool(page.title and page.title in duplicate_values)),
            "Issue": issue.descricao if issue else None,
            "Severity": severity,
        },
    )


def _build_descriptions_rows(
    pages: list[Page], issues_by_page: dict[int, list[Issue]]
) -> list[dict[str, object]]:
    duplicate_values = _duplicate_values(pages, "meta_description")
    return _build_issue_detail_rows(
        pages,
        issues_by_page,
        ("description_",),
        lambda page, issue, severity: {
            "URL": page.url,
            "Description": page.meta_description,
            "Length": page.meta_description_length,
            "Duplicate": _yes_no(
                bool(
                    page.meta_description and page.meta_description in duplicate_values
                )
            ),
            "Issue": issue.descricao if issue else None,
            "Severity": severity,
        },
    )


def _build_h1_rows(
    pages: list[Page], issues_by_page: dict[int, list[Issue]]
) -> list[dict[str, object]]:
    return _build_issue_detail_rows(
        pages,
        issues_by_page,
        ("h1_",),
        lambda page, issue, severity: {
            "URL": page.url,
            "H1": page.h1,
            "H1 Count": page.h1_count,
            "Issue": issue.descricao if issue else None,
            "Severity": severity,
        },
    )


def _build_canonical_rows(
    pages: list[Page], issues_by_page: dict[int, list[Issue]]
) -> list[dict[str, object]]:
    return _build_issue_detail_rows(
        pages,
        issues_by_page,
        ("canonical_",),
        lambda page, issue, severity: {
            "URL": page.url,
            "Canonical Declared": page.canonical_tag,
            "Match": _canonical_match(page),
            "Issue": issue.descricao if issue else None,
            "Severity": severity,
        },
    )


def _build_links_rows(links, page_by_url: dict[str, Page]) -> list[dict[str, object]]:
    return [
        {
            "Source URL": link.source_url,
            "Target URL": link.target_url,
            "Anchor Text": link.anchor_text,
            "Rel": link.rel,
            "Is Internal": _yes_no(link.is_internal),
            "Target Status": (
                page_by_url.get(link.target_url).status_http
                if link.target_url in page_by_url
                else None
            ),
        }
        for link in links
    ]


def _build_images_rows(images, page_by_id: dict[int, Page]) -> list[dict[str, object]]:
    return [
        {
            "Page URL": (
                page_by_id[image.page_id].url if image.page_id in page_by_id else None
            ),
            "Image Src": image.src,
            "Alt": image.alt,
            "Missing Alt": _yes_no(image.missing_alt),
            "Width": image.width,
            "Height": image.height,
        }
        for image in images
    ]


def _build_sitemap_rows(
    sitemap_entries: list[SitemapEntry],
    pages: list[Page],
    page_by_url: dict[str, Page],
) -> list[dict[str, object]]:
    sitemap_urls = {entry.url for entry in sitemap_entries}
    ordered_urls = list(
        dict.fromkeys(
            [entry.url for entry in sitemap_entries] + [page.url for page in pages]
        )
    )
    return [
        {
            "URL": url,
            "In Sitemap": _yes_no(url in sitemap_urls),
            "In Crawl": _yes_no(url in page_by_url),
            "Status HTTP": (
                page_by_url.get(url).status_http if url in page_by_url else None
            ),
            "Indexable": (
                _yes_no(page_by_url.get(url).indexable) if url in page_by_url else None
            ),
        }
        for url in ordered_urls
    ]


def _build_google_news_rows(
    pages: list[Page],
    issues_by_page: dict[int, list[Issue]],
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for page in pages:
        issue_types = [
            issue.tipo
            for issue in issues_by_page.get(page.id, [])
            if issue.tipo.startswith("news_") or issue.tipo.startswith("discover_")
        ]
        rows.append(
            {
                "URL": page.url,
                "Schema Found": page.news_schema_types or "None",
                "Missing Fields": page.news_missing_fields,
                "Date Published": page.news_date_published,
                "Author": page.news_author,
                "Publisher": page.news_publisher,
                "News Score": _news_score(page, issue_types),
            }
        )
    return rows


def _build_issue_detail_rows(pages, issues_by_page, prefixes, row_builder):
    rows: list[dict[str, object]] = []
    for page in pages:
        matched_issues = [
            issue
            for issue in issues_by_page.get(page.id, [])
            if issue.tipo.startswith(prefixes)
        ]
        if not matched_issues:
            rows.append(row_builder(page, None, None))
            continue
        for issue in matched_issues:
            rows.append(row_builder(page, issue, issue.severidade.value))
    return rows


def _group_issues_by_page(issues: list[Issue]) -> dict[int, list[Issue]]:
    grouped: dict[int, list[Issue]] = {}
    for issue in issues:
        if issue.page_id is None:
            continue
        grouped.setdefault(issue.page_id, []).append(issue)
    return grouped


def _duplicate_values(pages: list[Page], field_name: str) -> set[str]:
    values = [value.strip() for page in pages if (value := getattr(page, field_name))]
    return {value for value, total in Counter(values).items() if total > 1}


def _canonical_match(page: Page) -> str:
    if not page.canonical_tag:
        return "Missing"
    return "Yes" if page.canonical_tag == page.url else "No"


def _add_sheet(
    workbook: Workbook,
    title: str,
    rows: list[dict[str, object]],
    severity_key: str | None = None,
) -> None:
    worksheet = workbook.create_sheet(title)
    headers = list(rows[0].keys()) if rows else []
    if not headers:
        headers = ["Message"]
        rows = [{"Message": "No data"}]

    worksheet.append(headers)
    severity_index = (
        headers.index(severity_key) + 1 if severity_key in headers else None
    )

    for row in rows:
        worksheet.append([row.get(header) for header in headers])
        if severity_index is not None:
            severity = worksheet.cell(worksheet.max_row, severity_index).value
            fill = SEVERITY_FILLS.get(str(severity)) if severity else None
            if fill is not None:
                for cell in worksheet[worksheet.max_row]:
                    cell.fill = fill

    for cell in worksheet[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT

    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    _autosize_columns(worksheet)


def _autosize_columns(worksheet) -> None:
    for column_cells in worksheet.columns:
        length = max(len(str(cell.value or "")) for cell in column_cells)
        worksheet.column_dimensions[column_cells[0].column_letter].width = min(
            length + 2, 60
        )


def _yes_no(value: bool | None) -> str | None:
    if value is None:
        return None
    return "Yes" if value else "No"


def _kb(size_bytes: int | None) -> float | None:
    if size_bytes is None:
        return None
    return round(size_bytes / 1024, 2)


def _news_score(page: Page, issue_types: list[str]) -> int:
    score = 100
    critical_types = {
        "news_missing_schema",
        "news_missing_date_published",
        "news_date_format_invalid",
        "news_missing_author",
        "news_missing_publisher",
        "news_sitemap_missing_date",
    }
    warning_types = {
        "news_missing_image",
        "news_image_too_small",
        "news_title_too_long",
        "news_date_modified_missing",
        "discover_missing_large_image",
    }
    info_types = {"news_missing_og_article", "news_publisher_center_logo"}

    score -= sum(20 for issue_type in issue_types if issue_type in critical_types)
    score -= sum(8 for issue_type in issue_types if issue_type in warning_types)
    score -= sum(4 for issue_type in issue_types if issue_type in info_types)
    if not page.has_schema_org:
        score = min(score, 50)
    return max(score, 0)
