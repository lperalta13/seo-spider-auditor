from urllib.parse import urldefrag, urljoin, urlparse, urlunparse

_ALLOWED_SCHEMES = {"http", "https"}


def normalize_url(url: str, base_url: str) -> str:
    absolute_url = urljoin(base_url, url.strip())
    without_fragment, _ = urldefrag(absolute_url)
    parsed = urlparse(without_fragment)

    scheme = parsed.scheme.lower()
    hostname = (parsed.hostname or "").lower()
    if not scheme or not hostname:
        return without_fragment

    netloc = _build_netloc(parsed, hostname)
    path = parsed.path or "/"
    if path != "/":
        path = path.rstrip("/")

    return urlunparse((scheme, netloc, path, parsed.params, parsed.query, ""))


def is_valid_url(url: str) -> bool:
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    return scheme in _ALLOWED_SCHEMES and bool(parsed.netloc)


def is_internal_url(url: str, base_domain: str) -> bool:
    normalized_base = extract_domain(base_domain) or base_domain.lower().strip()
    return bool(normalized_base) and extract_domain(url) == normalized_base


def extract_domain(url: str) -> str:
    return (urlparse(url.strip()).hostname or "").lower()


def _build_netloc(parsed, hostname: str) -> str:
    if ":" in hostname and not hostname.startswith("["):
        hostname = f"[{hostname}]"

    if parsed.port:
        return f"{hostname}:{parsed.port}"

    return hostname
