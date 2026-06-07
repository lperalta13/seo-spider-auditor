from __future__ import annotations

from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select

from app.storage.database import get_session
from app.storage.models import Crawl, Issue, IssueSeverity, Page
from app.storage.repositories import CrawlRepository, IssueRepository, PageRepository

CATEGORY_ORDER = [
    "Titles",
    "Descriptions",
    "H1",
    "Canonicals",
    "Links",
    "Imagens",
    "Velocidade",
]
CATEGORY_RULES = {
    "Titles": {
        "types": ("title_",),
        "label": "Titles",
        "fallback": lambda pages, _: _coverage_score(
            pages,
            lambda page: bool(page.title) and 30 <= (page.title_length or 0) <= 60,
        ),
    },
    "Descriptions": {
        "types": ("description_",),
        "label": "Descriptions",
        "fallback": lambda pages, _: _coverage_score(
            pages,
            lambda page: bool(page.meta_description)
            and 70 <= (page.meta_description_length or 0) <= 160,
        ),
    },
    "H1": {
        "types": ("h1_",),
        "label": "H1",
        "fallback": lambda pages, _: _coverage_score(pages, lambda page: (page.h1_count or 0) == 1),
    },
    "Canonicals": {
        "types": ("canonical_",),
        "label": "Canonicals",
        "fallback": lambda pages, _: _coverage_score(
            pages,
            lambda page: bool(page.canonical_tag) and page.canonical_tag == page.url,
        ),
    },
    "Links": {
        "types": (
            "broken_internal_link",
            "broken_external_link",
            "anchor_text_empty",
            "orphan_page",
            "orphan_page_confirmed",
            "redirect_chain",
            "url_not_in_sitemap",
            "url_in_sitemap_not_crawled",
            "noindex_in_sitemap",
        ),
        "label": "Links",
        "fallback": lambda pages, issues: _issue_score(
            pages,
            [
                issue
                for issue in issues
                if issue.tipo
                in {
                    "broken_internal_link",
                    "broken_external_link",
                    "anchor_text_empty",
                    "orphan_page",
                    "orphan_page_confirmed",
                    "redirect_chain",
                    "url_not_in_sitemap",
                    "url_in_sitemap_not_crawled",
                    "noindex_in_sitemap",
                }
            ],
        ),
    },
    "Imagens": {
        "types": ("image_",),
        "label": "Imagens",
        "fallback": lambda pages, _: _coverage_score(
            pages,
            lambda page: page.status_http is not None,
        ),
    },
    "Velocidade": {
        "types": ("high_crawl_depth",),
        "label": "Velocidade",
        "fallback": lambda pages, _: _speed_score(pages),
    },
}
IMPACT_BY_TYPE = {
    "title_missing": "Reduz o potencial de ranking e piora o CTR organico.",
    "title_duplicate": "Dilui relevancia semantica entre paginas similares.",
    "title_too_short": "Enfraquece contexto e tende a reduzir cliques.",
    "title_too_long": "Pode truncar no SERP e perder mensagem principal.",
    "description_missing": "Diminui a capacidade de influenciar snippets e CTR.",
    "description_duplicate": "Repete mensagens e dificulta diferenciar URLs.",
    "description_too_short": "Limita contexto para mecanismos e usuarios.",
    "description_too_long": "Aumenta truncamento e reduz clareza do snippet.",
    "h1_missing": "Enfraquece a hierarquia de conteudo e a compreensao tematica.",
    "h1_multiple": "Torna a estrutura da pagina menos clara para SEO e UX.",
    "canonical_missing": "Aumenta risco de sinais duplicados e consolidacao fraca.",
    "canonical_self_referencing_wrong": "Pode consolidar autoridade na URL errada.",
    "status_4xx": "Impede acesso a paginas e desperdiça equity de links internos.",
    "status_5xx": "Prejudica rastreamento e confianca do site para buscadores.",
    "image_missing_alt": "Reduz acessibilidade e sinais semanticos das imagens.",
    "broken_internal_link": "Bloqueia descoberta de paginas e piora navegacao.",
    "broken_external_link": "Afeta experiencia do usuario e confianca editorial.",
    "anchor_text_empty": "Enfraquece contexto semantico passado pelos links.",
    "orphan_page": "Dificulta descoberta e distribuicao de autoridade interna.",
    "orphan_page_confirmed": "Indica isolamento estrutural com baixa chance de descoberta.",
    "redirect_chain": "Aumenta latencia e perda de sinais em redirecionamentos.",
    "url_not_in_sitemap": "Diminui cobertura declarada do site para buscadores.",
    "url_in_sitemap_not_crawled": "Sinaliza divergencia entre sitemap e realidade do site.",
    "noindex_in_sitemap": "Envia sinais conflitantes sobre indexacao desejada.",
    "high_crawl_depth": "Indica acesso tardio e descoberta menos eficiente.",
    "news_missing_schema": "Remove sinais estruturados essenciais para Google News e elegibilidade editorial.",
    "news_missing_date_published": "Compromete entendimento de frescor e elegibilidade em noticias.",
    "news_date_format_invalid": "Pode invalidar o dado temporal consumido por Google News.",
    "news_missing_author": "Reduz confianca editorial e sinais de autoria do conteudo.",
    "news_missing_publisher": "Enfraquece a identificacao da publicacao no ecossistema de noticias.",
    "news_sitemap_missing_date": "Prejudica interpretacao de atualidade no sitemap de noticias.",
    "news_missing_image": "Limita elegibilidade visual e desempenho em superficies de noticias.",
    "news_image_too_small": "Reduz potencial de destaque visual no Discover.",
    "news_title_too_long": "Aumenta truncamento em superficies de noticias.",
    "news_date_modified_missing": "Dificulta sinalizacao de atualizacao editorial.",
    "discover_missing_large_image": "Reduz elegibilidade para destaque com imagem grande no Discover.",
    "news_missing_og_article": "Enfraquece consistencia entre metadados sociais e editoriais.",
    "news_publisher_center_logo": "Pode prejudicar consistencia visual e sinais de marca editorial.",
}
RECOMMENDATIONS_BY_TYPE = {
    "title_missing": "Criar titles unicos e descritivos para paginas sem title.",
    "title_duplicate": "Reescrever titles duplicados com foco na intencao de cada URL.",
    "title_too_short": "Expandir titles curtos para incluir contexto principal e palavra-chave.",
    "title_too_long": "Enxugar titles longos para manter clareza antes do truncamento.",
    "description_missing": "Adicionar meta descriptions unicas nas paginas afetadas.",
    "description_duplicate": "Diferenciar meta descriptions por tipo de pagina e objetivo.",
    "description_too_short": "Enriquecer descricoes curtas com proposta de valor clara.",
    "description_too_long": "Resumir descricoes longas para manter leitura completa no SERP.",
    "h1_missing": "Adicionar um H1 unico por pagina alinhado ao title e ao conteudo.",
    "h1_multiple": "Manter apenas um H1 principal e reorganizar subtitulos em H2/H3.",
    "canonical_missing": "Definir canonical autocanonica nas paginas indexaveis.",
    "canonical_self_referencing_wrong": "Corrigir canonicals apontando para a URL final correta.",
    "status_4xx": "Remover links para URLs 4xx ou redirecionar/restaurar as paginas.",
    "status_5xx": "Investigar falhas do servidor e estabilizar as URLs afetadas.",
    "image_missing_alt": "Preencher atributos alt descritivos nas imagens relevantes.",
    "broken_internal_link": "Corrigir destinos internos quebrados no menu e no conteudo.",
    "broken_external_link": "Atualizar ou remover referencias externas indisponiveis.",
    "anchor_text_empty": "Adicionar texto ancora descritivo aos links vazios.",
    "orphan_page": "Criar inlinks internos para as paginas isoladas.",
    "orphan_page_confirmed": "Incluir paginas orfas na navegacao e nas trilhas internas.",
    "redirect_chain": "Reduzir cadeias para no maximo um redirecionamento.",
    "url_not_in_sitemap": "Adicionar URLs indexaveis importantes ao sitemap XML.",
    "url_in_sitemap_not_crawled": "Revisar URLs de sitemap que nao existem ou nao respondem.",
    "noindex_in_sitemap": "Remover URLs noindex do sitemap ou rever a politica de indexacao.",
    "high_crawl_depth": "Aproximar paginas profundas de hubs e menus principais.",
    "news_missing_schema": "Adicionar JSON-LD valido nas paginas editoriais e indexaveis.",
    "news_missing_date_published": "Preencher datePublished em ISO 8601 no NewsArticle.",
    "news_date_format_invalid": "Corrigir datePublished para ISO 8601 completo com timezone.",
    "news_missing_author": "Informar author.name no schema de noticias.",
    "news_missing_publisher": "Informar publisher.name e entidade editorial no schema.",
    "news_sitemap_missing_date": "Preencher news:publication_date no sitemap de noticias.",
    "news_missing_image": "Definir image no NewsArticle com a imagem principal da materia.",
    "news_image_too_small": "Usar imagem principal com largura minima de 1200px.",
    "news_title_too_long": "Enxugar headlines para ate 110 caracteres.",
    "news_date_modified_missing": "Adicionar dateModified em artigos atualizados.",
    "discover_missing_large_image": "Garantir ao menos uma imagem >= 1200px na pagina.",
    "news_missing_og_article": 'Definir og:type="article" nas paginas de noticia.',
    "news_publisher_center_logo": "Ajustar publisher.logo para a recomendacao 600x60.",
}


class ExecutiveReport:
    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url

    def generate(
        self,
        crawl_id: int,
        output_path: str | Path,
        format: str,
    ) -> Path:
        normalized_format = format.lower()
        if normalized_format not in {"markdown", "html"}:
            raise ValueError("Formato nao suportado. Use markdown ou html.")

        context = _build_report_context(crawl_id, self.database_url)
        target_path = _resolve_output_path(output_path, crawl_id, normalized_format)
        target_path.parent.mkdir(parents=True, exist_ok=True)

        content = (
            _render_markdown(context)
            if normalized_format == "markdown"
            else _render_html(context)
        )
        target_path.write_text(content, encoding="utf-8")
        return target_path


def _build_report_context(crawl_id: int, database_url: str | None) -> dict[str, Any]:
    with get_session(database_url) as session:
        crawl = CrawlRepository(session).get_by_id(crawl_id)
        if crawl is None:
            raise ValueError(f"Crawl {crawl_id} nao encontrado.")

        pages = PageRepository(session).get_by_crawl_id(crawl_id)
        issues = IssueRepository(session).get_by_crawl_id(crawl_id)
        previous_crawl = _find_previous_crawl(session, crawl)
        previous_pages = (
            PageRepository(session).get_by_crawl_id(previous_crawl.id)
            if previous_crawl is not None
            else []
        )
        previous_issues = (
            IssueRepository(session).get_by_crawl_id(previous_crawl.id)
            if previous_crawl is not None
            else []
        )

    category_scores = calculate_category_scores(pages, issues)
    overall_score = round(mean(item["score"] for item in category_scores))
    current_signatures = _issue_signatures(issues, pages)
    previous_signatures = _issue_signatures(previous_issues, previous_pages)
    severity_counter = Counter(issue.severidade.value for issue in issues)
    affected_pages_by_category = _affected_pages_by_category(pages, issues)

    delta = None
    if previous_crawl is not None:
        previous_scores = calculate_category_scores(previous_pages, previous_issues)
        delta = {
            "previous_crawl_id": previous_crawl.id,
            "previous_score": round(mean(item["score"] for item in previous_scores)),
            "resolved_issues": max(len(previous_signatures - current_signatures), 0),
            "new_issues": max(len(current_signatures - previous_signatures), 0),
        }

    return {
        "crawl": crawl,
        "duration": _format_duration(crawl.created_at, crawl.finished_at),
        "pages": pages,
        "issues": issues,
        "total_pages": len(pages),
        "category_scores": category_scores,
        "overall_score": overall_score,
        "overall_label": _score_label(overall_score),
        "overall_tone": _score_tone(overall_score),
        "summary_sentences": _build_summary(crawl, pages, issues, overall_score),
        "top_critical_issues": _top_critical_issues(issues, pages),
        "category_issue_rows": _category_issue_rows(pages, issues, affected_pages_by_category),
        "recommendations": _prioritized_recommendations(issues),
        "delta": delta,
        "generated_at": crawl.finished_at or crawl.created_at,
        "critical_count": severity_counter.get("critical", 0),
        "warning_count": severity_counter.get("warning", 0),
        "info_count": severity_counter.get("info", 0),
        "google_news_rows": _google_news_rows(pages, issues),
    }


def calculate_category_scores(
    pages: list[Page],
    issues: list[Issue],
) -> list[dict[str, Any]]:
    scores: list[dict[str, Any]] = []
    for category_name in CATEGORY_ORDER:
        rules = CATEGORY_RULES[category_name]
        category_issues = _issues_for_category(issues, rules["types"])
        score = _score_from_issues_or_fallback(
            pages,
            category_issues,
            lambda: rules["fallback"](pages, category_issues),
        )
        scores.append(
            {
                "name": category_name,
                "label": rules["label"],
                "score": score,
                "classification": _score_label(score),
            }
        )
    return scores


def _find_previous_crawl(session, crawl: Crawl) -> Crawl | None:
    stmt = (
        select(Crawl)
        .where(Crawl.url_base == crawl.url_base, Crawl.created_at < crawl.created_at)
        .order_by(Crawl.created_at.desc(), Crawl.id.desc())
        .limit(1)
    )
    return session.scalar(stmt)


def _resolve_output_path(output_path: str | Path, crawl_id: int, format: str) -> Path:
    base_path = Path(output_path)
    suffix = ".md" if format == "markdown" else ".html"
    if base_path.suffix.lower() == suffix:
        return base_path
    if base_path.suffix:
        return base_path.with_suffix(suffix)
    return base_path / f"crawl_{crawl_id}_executive_report{suffix}"


def _render_markdown(context: dict[str, Any]) -> str:
    lines = [
        f"# Relatorio Executivo SEO - Crawl {context['crawl'].id}",
        "",
        "## Cabecalho",
        f"- URL do site: {context['crawl'].url_base}",
        f"- Data do crawl: {context['crawl'].created_at.isoformat(sep=' ', timespec='seconds')}",
        f"- Duracao: {context['duration']}",
        f"- Total de paginas: {context['total_pages']}",
        "",
        "## Score SEO Geral",
        f"- Score: {context['overall_score']}/100",
        f"- Classificacao: {context['overall_label']}",
        "",
        "## Score por Categoria",
        "| Categoria | Score | Classificacao |",
        "| --- | ---: | --- |",
    ]
    lines.extend(
        f"| {item['label']} | {item['score']} | {item['classification']} |"
        for item in context["category_scores"]
    )
    lines.extend(
        [
            "",
            "## Resumo Executivo",
            *[f"{index}. {sentence}" for index, sentence in enumerate(context["summary_sentences"], start=1)],
            "",
            "## Google News",
            "| URL | Schema | Campos ausentes | Data publicacao | Autor | Publisher | Score News |",
            "| --- | --- | --- | --- | --- | --- | ---: |",
        ]
    )
    lines.extend(
        f"| {item['url']} | {item['schema']} | {item['missing_fields']} | {item['date_published']} | {item['author']} | {item['publisher']} | {item['score']} |"
        for item in context["google_news_rows"]
    )
    lines.extend(
        [
            "",
            "## Top 10 Problemas Criticos",
        ]
    )
    if context["top_critical_issues"]:
        for item in context["top_critical_issues"]:
            urls = ", ".join(item["urls"]) if item["urls"] else "N/A"
            lines.extend(
                [
                    f"### {item['type']} ({item['count']} ocorrencias)",
                    f"- Descricao: {item['description']}",
                    f"- URLs afetadas: {urls}",
                    f"- Impacto esperado: {item['impact']}",
                ]
            )
    else:
        lines.append("Nenhum problema critico encontrado.")

    lines.extend(
        [
            "",
            "## Problemas por Categoria",
            "| Categoria | Issues | Paginas afetadas | % de paginas afetadas |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    lines.extend(
        f"| {item['category']} | {item['issue_count']} | {item['affected_pages']} | {item['affected_percent']}% |"
        for item in context["category_issue_rows"]
    )
    lines.extend(["", "## Recomendacoes Priorizadas"])
    for item in context["recommendations"]:
        lines.append(
            f"- [{item['severity'].upper()}] {item['recommendation']} ({item['issue_type']}, {item['count']} ocorrencias)"
        )

    lines.extend(["", "## Comparacao com Crawl Anterior"])
    if context["delta"] is None:
        lines.append("Nenhum crawl anterior encontrado para comparacao.")
    else:
        delta = context["delta"]
        lines.extend(
            [
                f"- Crawl anterior: {delta['previous_crawl_id']}",
                f"- Score anterior vs atual: {delta['previous_score']} -> {context['overall_score']}",
                f"- Issues resolvidos: {delta['resolved_issues']}",
                f"- Issues novos: {delta['new_issues']}",
            ]
        )
    return "\n".join(lines) + "\n"


def _render_html(context: dict[str, Any]) -> str:
    template_dir = Path(__file__).parent / "templates"
    environment = Environment(
        loader=FileSystemLoader(template_dir),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = environment.get_template("executive_report.html")
    return template.render(**context)


def _format_duration(started_at, finished_at) -> str:
    if finished_at is None:
        return "-"
    return str(finished_at - started_at)


def _score_label(score: int) -> str:
    if score >= 90:
        return "Excelente"
    if score >= 70:
        return "Bom"
    if score >= 50:
        return "Regular"
    return "Critico"


def _score_tone(score: int) -> str:
    if score >= 90:
        return "good"
    if score >= 70:
        return "info"
    if score >= 50:
        return "warning"
    return "critical"


def _coverage_score(pages: list[Page], predicate) -> int:
    if not pages:
        return 100
    ratio = sum(1 for page in pages if predicate(page)) / len(pages)
    return round(ratio * 100)


def _score_from_issues_or_fallback(
    pages: list[Page],
    issues: list[Issue],
    fallback,
) -> int:
    if not pages:
        return 100
    if not issues:
        return fallback()
    affected_page_ids = {issue.page_id for issue in issues if issue.page_id is not None}
    missing_page_refs = sum(1 for issue in issues if issue.page_id is None)
    affected_total = min(len(pages), len(affected_page_ids) + missing_page_refs)
    return max(0, round(100 - (affected_total / len(pages) * 100)))


def _issue_score(pages: list[Page], issues: list[Issue]) -> int:
    if not pages:
        return 100
    penalties = {"critical": 30, "warning": 12, "info": 5}
    issue_count = Counter(issue.severidade.value for issue in issues)
    total_penalty = sum(
        issue_count[severity] * penalty for severity, penalty in penalties.items()
    )
    normalized_penalty = min(total_penalty / len(pages), 100)
    return max(0, round(100 - normalized_penalty))


def _speed_score(pages: list[Page]) -> int:
    if not pages:
        return 100
    scores: list[int] = []
    for page in pages:
        response_time = page.response_time_ms
        if response_time is None:
            continue
        if response_time <= 500:
            scores.append(100)
        elif response_time <= 1000:
            scores.append(80)
        elif response_time <= 2000:
            scores.append(55)
        else:
            scores.append(25)
    if not scores:
        return 100
    return round(mean(scores))


def _issues_for_category(issues: list[Issue], types: tuple[str, ...]) -> list[Issue]:
    return [issue for issue in issues if issue.tipo.startswith(types) or issue.tipo in types]


def _issue_signatures(issues: list[Issue], pages: list[Page]) -> set[tuple[str, str]]:
    page_by_id = {page.id: page.url for page in pages}
    return {
        (issue.tipo, page_by_id.get(issue.page_id, issue.descricao))
        for issue in issues
    }


def _build_summary(
    crawl: Crawl,
    pages: list[Page],
    issues: list[Issue],
    overall_score: int,
) -> list[str]:
    issue_counts = Counter(issue.severidade.value for issue in issues)
    slow_pages = sum(1 for page in pages if (page.response_time_ms or 0) > 1000)
    top_issue = Counter(issue.tipo for issue in issues).most_common(1)
    top_issue_text = top_issue[0][0] if top_issue else "sem predominancia clara de issues"
    indexable_pages = sum(1 for page in pages if page.indexable is True)
    duration = _format_duration(crawl.created_at, crawl.finished_at)
    return [
        f"O crawl de {crawl.url_base} analisou {len(pages)} paginas em {duration}, com {indexable_pages} URLs indexaveis.",
        f"O score SEO geral ficou em {overall_score}/100, classificado como {_score_label(overall_score)}.",
        f"Foram identificados {issue_counts.get('critical', 0)} problemas criticos, {issue_counts.get('warning', 0)} alertas e {issue_counts.get('info', 0)} observacoes.",
        f"O padrao de issue mais frequente foi {top_issue_text}, enquanto {slow_pages} paginas apresentaram tempo de resposta acima de 1 segundo.",
    ]


def _top_critical_issues(issues: list[Issue], pages: list[Page]) -> list[dict[str, Any]]:
    critical_issues = [issue for issue in issues if issue.severidade == IssueSeverity.CRITICAL]
    page_by_id = {page.id: page.url for page in pages}
    grouped: dict[str, list[Issue]] = {}
    for issue in critical_issues:
        grouped.setdefault(issue.tipo, []).append(issue)

    top_rows = []
    for issue_type, grouped_issues in sorted(
        grouped.items(),
        key=lambda item: (-len(item[1]), item[0]),
    )[:10]:
        top_rows.append(
            {
                "type": issue_type,
                "count": len(grouped_issues),
                "description": grouped_issues[0].descricao,
                "urls": [
                    page_by_id[issue.page_id]
                    for issue in grouped_issues
                    if issue.page_id in page_by_id
                ][:5],
                "impact": IMPACT_BY_TYPE.get(
                    issue_type, "Pode reduzir rastreamento, indexacao ou relevancia organica."
                ),
            }
        )
    return top_rows


def _affected_pages_by_category(
    pages: list[Page],
    issues: list[Issue],
) -> dict[str, set[int]]:
    valid_page_ids = {page.id for page in pages}
    affected: dict[str, set[int]] = {category: set() for category in CATEGORY_ORDER}
    for category_name in CATEGORY_ORDER:
        category_issues = _issues_for_category(issues, CATEGORY_RULES[category_name]["types"])
        affected[category_name] = {
            issue.page_id for issue in category_issues if issue.page_id in valid_page_ids
        }
    return affected


def _category_issue_rows(
    pages: list[Page],
    issues: list[Issue],
    affected_pages_by_category: dict[str, set[int]],
) -> list[dict[str, Any]]:
    total_pages = len(pages) or 1
    rows = []
    for category_name in CATEGORY_ORDER:
        category_issues = _issues_for_category(issues, CATEGORY_RULES[category_name]["types"])
        affected_pages = len(affected_pages_by_category[category_name])
        rows.append(
            {
                "category": category_name,
                "issue_count": len(category_issues),
                "affected_pages": affected_pages,
                "affected_percent": round((affected_pages / total_pages) * 100, 1),
            }
        )
    return rows


def _prioritized_recommendations(issues: list[Issue]) -> list[dict[str, Any]]:
    grouped = Counter((issue.severidade.value, issue.tipo) for issue in issues)
    severity_order = {"critical": 0, "warning": 1, "info": 2}
    recommendations = []
    for (severity, issue_type), count in sorted(
        grouped.items(),
        key=lambda item: (severity_order[item[0][0]], -item[1], item[0][1]),
    ):
        recommendations.append(
            {
                "severity": severity,
                "issue_type": issue_type,
                "count": count,
                "recommendation": RECOMMENDATIONS_BY_TYPE.get(
                    issue_type,
                    "Revisar este padrao e corrigir as URLs afetadas primeiro nas paginas mais importantes.",
                ),
            }
        )
    return recommendations


def _google_news_rows(
    pages: list[Page],
    issues: list[Issue],
) -> list[dict[str, Any]]:
    issue_types_by_page: dict[int, list[str]] = {}
    for issue in issues:
        if issue.page_id is None:
            continue
        if not (
            issue.tipo.startswith("news_") or issue.tipo.startswith("discover_")
        ):
            continue
        issue_types_by_page.setdefault(issue.page_id, []).append(issue.tipo)

    return [
        {
            "url": page.url,
            "schema": page.news_schema_types or "None",
            "missing_fields": page.news_missing_fields or "-",
            "date_published": page.news_date_published or "-",
            "author": page.news_author or "-",
            "publisher": page.news_publisher or "-",
            "score": _google_news_score(page, issue_types_by_page.get(page.id, [])),
        }
        for page in pages
    ]


def _google_news_score(page: Page, issue_types: list[str]) -> int:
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

    if page.has_schema_org is False:
        score = min(score, 40)
    return max(score, 0)
