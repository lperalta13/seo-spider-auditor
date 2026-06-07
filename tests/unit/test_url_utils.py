from app.crawler.url_utils import (
    extract_domain,
    is_internal_url,
    is_valid_url,
    normalize_url,
)


def test_normalize_url_resolves_relative_and_removes_fragment() -> None:
    result = normalize_url("../sobre/#equipe", "https://Example.COM/blog/post/")

    assert result == "https://example.com/blog/sobre"


def test_normalize_url_keeps_query_and_normalizes_trailing_slash() -> None:
    result = normalize_url(
        "https://Example.COM/produtos/?utm=abc#detalhes",
        "https://example.com",
    )

    assert result == "https://example.com/produtos?utm=abc"


def test_normalize_url_keeps_root_trailing_slash() -> None:
    result = normalize_url("https://Example.COM", "https://example.com/base")

    assert result == "https://example.com/"


def test_is_valid_url_accepts_only_http_and_https() -> None:
    assert is_valid_url("https://example.com")
    assert is_valid_url("http://example.com/pagina")
    assert not is_valid_url("/relativa")
    assert not is_valid_url("mailto:contato@example.com")
    assert not is_valid_url("tel:+5511999999999")
    assert not is_valid_url("javascript:alert(1)")
    assert not is_valid_url("ftp://example.com/file")


def test_extract_domain_lowercases_hostname() -> None:
    assert extract_domain("https://WWW.Example.COM/path") == "www.example.com"


def test_is_internal_url_compares_with_base_domain() -> None:
    assert is_internal_url("https://example.com/sobre", "example.com")
    assert is_internal_url("https://example.com/sobre", "https://example.com")
    assert not is_internal_url("https://blog.example.com", "example.com")
    assert not is_internal_url("https://external.com", "example.com")
