from app.parser.schema_parser import SchemaParser


def test_parse_complete_news_article() -> None:
    html = """
    <html><body>
    <script type="application/ld+json">
    {
      "@context": "https://schema.org",
      "@type": "NewsArticle",
      "headline": "Materia completa",
      "datePublished": "2026-06-07T10:30:00-03:00",
      "dateModified": "2026-06-07T11:00:00-03:00",
      "author": {"@type": "Person", "name": "Ana Reporter"},
      "publisher": {
        "@type": "Organization",
        "name": "Portal Exemplo",
        "logo": {
          "@type": "ImageObject",
          "url": "https://example.com/logo.png",
          "width": 600,
          "height": 60
        }
      },
      "image": ["https://example.com/cover.jpg"]
    }
    </script>
    </body></html>
    """

    items = SchemaParser().parse(html)

    assert len(items) == 1
    assert items[0]["type"] == "NewsArticle"
    assert items[0]["missing_fields"] == []
    assert items[0]["author_name"] == "Ana Reporter"
    assert items[0]["publisher_logo"] == "https://example.com/logo.png"


def test_parse_incomplete_news_article() -> None:
    html = """
    <script type="application/ld+json">
    {
      "@context": "https://schema.org",
      "@type": "NewsArticle",
      "headline": "Materia sem autor",
      "datePublished": "2026-06-07T10:30:00-03:00",
      "dateModified": "2026-06-07T11:00:00-03:00",
      "publisher": {"name": "Portal Exemplo", "logo": "https://example.com/logo.png"},
      "image": "https://example.com/cover.jpg"
    }
    </script>
    """

    items = SchemaParser().parse(html)

    assert items[0]["type"] == "NewsArticle"
    assert "author.name" in items[0]["missing_fields"]
    assert items[0]["author_name"] is None


def test_parse_multiple_json_ld_blocks() -> None:
    html = """
    <script type="application/ld+json">
    {"@context":"https://schema.org","@type":"BreadcrumbList"}
    </script>
    <script type="application/ld+json">
    {
      "@context":"https://schema.org",
      "@graph":[
        {"@type":"Organization","name":"Portal Exemplo"},
        {
          "@type":"NewsArticle",
          "headline":"Materia",
          "datePublished":"2026-06-07T10:30:00-03:00",
          "dateModified":"2026-06-07T11:00:00-03:00",
          "author":{"name":"Equipe"},
          "publisher":{"name":"Portal Exemplo","logo":{"url":"https://example.com/logo.png"}},
          "image":"https://example.com/cover.jpg"
        }
      ]
    }
    </script>
    """

    items = SchemaParser().parse(html)
    types = [item["type"] for item in items]

    assert "BreadcrumbList" in types
    assert "Organization" in types
    assert "NewsArticle" in types


def test_parse_page_without_json_ld() -> None:
    html = "<html><head><title>Sem schema</title></head><body><h1>Teste</h1></body></html>"

    items = SchemaParser().parse(html)

    assert items == []
