import re
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from models.judgment import Judgment


MAX_LOCAL_RESULTS = 50
MAX_QUERY_LENGTH = 1000


def _normalize_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""

    return " ".join(
        re.findall(r"[a-z0-9]+", value.casefold())
    )


def calculate_relevance(
    query: str,
    judgment: Judgment,
) -> float:
    """Calculate lexical retrieval relevance, not legal merit."""

    query_tokens = set(_normalize_text(query).split())

    if not query_tokens:
        return 0.0

    title_tokens = set(
        _normalize_text(judgment.title).split()
    )
    citation_tokens = set(
        _normalize_text(judgment.citation).split()
    )
    court_tokens = set(
        _normalize_text(judgment.court).split()
    )
    text_tokens = set(
        _normalize_text(judgment.judgment_text).split()
    )

    title_score = len(query_tokens & title_tokens) / len(query_tokens)
    citation_score = len(query_tokens & citation_tokens) / len(query_tokens)
    court_score = len(query_tokens & court_tokens) / len(query_tokens)
    text_score = len(query_tokens & text_tokens) / len(query_tokens)

    score = (
        title_score * 0.45
        + citation_score * 0.20
        + text_score * 0.30
        + court_score * 0.05
    )

    return round(min(score, 1.0), 4)


def search_local_judgments(
    db: Session,
    query: str,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Search locally stored judgments and rank lexical matches."""

    if not isinstance(query, str) or not query.strip():
        return []

    query = query.strip()[:MAX_QUERY_LENGTH]
    limit = max(1, min(limit, MAX_LOCAL_RESULTS))

    search_term = f"%{query}%"

    records = (
        db.query(Judgment)
        .filter(
            or_(
                Judgment.title.ilike(search_term),
                Judgment.citation.ilike(search_term),
                Judgment.case_number.ilike(search_term),
                Judgment.judgment_text.ilike(search_term),
            )
        )
        .order_by(Judgment.id.desc())
        .limit(limit)
        .all()
    )

    results = []

    for judgment in records:
        results.append({
            "judgment_id": judgment.id,
            "title": judgment.title,
            "citation": judgment.citation,
            "court": judgment.court,
            "decision_date": (
                judgment.decision_date.isoformat()
                if judgment.decision_date
                else None
            ),
            "source_url": judgment.source_url,
            "source_name": judgment.source_name,
            "verification_status": judgment.verification_status,
            "has_full_text": bool(
                judgment.judgment_text
                and judgment.judgment_text.strip()
            ),
            "relevance_score": calculate_relevance(
                query,
                judgment,
            ),
            "provider": "local_judgments",
        })

    results.sort(
        key=lambda item: (
            item["relevance_score"],
            item["judgment_id"],
        ),
        reverse=True,
    )

    return results


from services.legal_research.pakistan_case_law_mcp import search_cases


def search_external_judgments(
    query: str,
    limit: int = 10,
    judge: str | None = None,
) -> list[dict[str, Any]]:
    """Retrieve transient external case-law references through MCP."""

    if not isinstance(query, str) or not query.strip():
        return []

    query = query.strip()[:MAX_QUERY_LENGTH]
    limit = max(1, min(limit, 10))

    search_arguments = {
        "query": query,
        "limit": limit,
        "sort": "relevance",
    }

    if isinstance(judge, str) and judge.strip():
        search_arguments["judge"] = judge.strip()[:150]

    response = search_cases(**search_arguments)

    if not isinstance(response, dict):
        return []

    items = response.get("items", [])

    if not isinstance(items, list):
        return []

    results = []

    for item in items:
        if not isinstance(item, dict):
            continue

        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            continue

        citation = item.get("citation")
        court = item.get("court")
        year = item.get("year")
        url = item.get("url")
        snippet = item.get("snippet")

        if not isinstance(snippet, str):
            snippet = item.get("result")

        if not isinstance(snippet, str):
            snippet = ""

        searchable = FakeExternalJudgment(
            title=title,
            citation=citation,
            court=court,
            snippet=snippet,
        )

        results.append({
            "external_case_id": item.get("id"),
            "title": title.strip(),
            "citation": citation if isinstance(citation, str) else None,
            "court": court if isinstance(court, str) else None,
            "year": year,
            "source_url": url if isinstance(url, str) else None,
            "snippet": snippet[:5000],
            "provider": "pakistan_case_law_mcp",
            "relevance_score": calculate_relevance(
                query,
                searchable,
            ),
            "is_external_reference": True,
        })

    results.sort(
        key=lambda item: item["relevance_score"],
        reverse=True,
    )

    return results


class FakeExternalJudgment:
    def __init__(
        self,
        title: str,
        citation: str | None,
        court: str | None,
        snippet: str,
    ):
        self.title = title
        self.citation = citation
        self.court = court
        self.judgment_text = snippet
