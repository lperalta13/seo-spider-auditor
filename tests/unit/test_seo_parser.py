from pathlib import Path

from app.parser.seo_parser import SEOParser

FIXTURES_DIR = Path("tests/fixtures")


def _read_fixture(name: str) -> str:
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


def test_parse_page_without_title() -> None:
    parsed = SEOParser().parse(
        _read_fixture("page_sem_title.html"),
        "https://example.com/sem-title",
    )

    assert parsed["title"] is None
    assert parsed["title_length"] == 0
    assert parsed["meta_description"] == "Pagina sem title"
    assert parsed["indexable"] is True
    assert parsed["lang"] == "pt-BR"


def test_parse_page_with_noindex() -> None:
    parsed = SEOParser().parse(
        _read_fixture("page_com_noindex.html"),
        "https://example.com/noindex",
    )

    assert parsed["meta_robots"] == "noindex, nofollow"
    assert parsed["indexable"] is False
    assert parsed["h1_count"] == 1
    assert parsed["h2_count"] == 0


def test_parse_page_with_canonical() -> None:
    parsed = SEOParser().parse(
        _read_fixture("page_com_canonical.html"),
        "https://example.com/base",
    )

    assert parsed["canonical"] == "https://example.com/canonical-page"
    assert parsed["h1"] == "Canonical"
    assert parsed["h2_count"] == 1


def test_parse_complete_page() -> None:
    parsed = SEOParser().parse(
        _read_fixture("page_completa.html"),
        "https://example.com/page",
    )

    assert parsed["title"] == "Pagina completa de teste"
    assert parsed["title_length"] == len("Pagina completa de teste")
    assert parsed["meta_description_length"] == len(
        "Descricao completa de teste para parser SEO."
    )
    assert parsed["og_title"] == "OG Titulo"
    assert parsed["og_description"] == "OG Descricao"
    assert parsed["og_image"] == "https://example.com/og.jpg"
    assert parsed["schema_types"] == ["NewsArticle", "Person", "Thing"]
