from app.parser.link_parser import LinkParser


def test_link_parser_handles_internal_external_and_ignored_links() -> None:
    html = """
    <html>
      <body>
        <a href="/about"> About us </a>
        <a href="https://external.test/page" rel="nofollow external">External</a>
        <a href="contact#team">Contact</a>
        <a href="#comments">Fragment</a>
        <a href="javascript:void(0)">JS</a>
        <a href="mailto:test@example.com">Mail</a>
        <a href="tel:+550000000">Phone</a>
      </body>
    </html>
    """

    links = LinkParser().parse(html, "https://example.com/blog/post")

    assert links == [
        {
            "source_url": "https://example.com/blog/post",
            "target_url": "https://example.com/about",
            "anchor_text": "About us",
            "rel": None,
            "is_internal": True,
        },
        {
            "source_url": "https://example.com/blog/post",
            "target_url": "https://external.test/page",
            "anchor_text": "External",
            "rel": "nofollow external",
            "is_internal": False,
        },
        {
            "source_url": "https://example.com/blog/post",
            "target_url": "https://example.com/blog/contact",
            "anchor_text": "Contact",
            "rel": None,
            "is_internal": True,
        },
    ]
