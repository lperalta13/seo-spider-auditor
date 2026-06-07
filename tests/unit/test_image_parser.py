from app.parser.image_parser import ImageParser


def test_image_parser_extracts_images_and_missing_alt() -> None:
    html = """
    <html>
      <body>
        <img src="/hero.jpg" alt="Hero image" title="Hero" width="1200" height="630" />
        <img src="gallery/photo.jpg" alt="" />
        <img src="https://cdn.example.com/banner.png" />
      </body>
    </html>
    """

    images = ImageParser().parse(html, "https://example.com/news/story")

    assert images == [
        {
            "src": "https://example.com/hero.jpg",
            "alt": "Hero image",
            "title": "Hero",
            "width": 1200,
            "height": 630,
            "missing_alt": False,
        },
        {
            "src": "https://example.com/news/gallery/photo.jpg",
            "alt": "",
            "title": None,
            "width": None,
            "height": None,
            "missing_alt": True,
        },
        {
            "src": "https://cdn.example.com/banner.png",
            "alt": None,
            "title": None,
            "width": None,
            "height": None,
            "missing_alt": True,
        },
    ]
