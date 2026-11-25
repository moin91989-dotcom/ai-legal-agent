from typing import Any

from services.case_analysis import (
    CaseAnalysisError,
    _call_groq,
    _extract_json,
)


MAX_ISSUES = 20
MAX_QUERIES_PER_ISSUE = 5
MAX_QUERY_LENGTH = 1000


def _build_judgment_query_prompt(
    issues: list[dict[str, Any]],
) -> str:
    return f"""
You are a Pakistani case-law research query specialist.

Generate focused search queries to find relevant Pakistani court judgments.

Use ONLY the supplied legal issues.
Do not invent case names, citations, judges, court decisions or legal facts.

For each issue:
- Generate 3 to 5 distinct judgment search queries.
- Use relevant legal principles and terminology.
- Include Pakistani case-law context.
- Target relevant constitutional and statutory interpretation,
  judicial precedents and applicable legal principles.
- Where relevant, include the specific legal provision mentioned
  in the supplied issue.
- Do not generate legislation-only searches.
- Do not assume a judgment supports or opposes the issue.
- Avoid duplicate or nearly identical queries.

Return ONLY valid JSON in this exact structure:

{{
    "queries": [
        {{
            "issue_index": 0,
            "query_text": "search query here",
            "query_type": "judgment"
        }}
    ]
}}

Rules:
- issue_index must match the supplied issue's zero-based position.
- query_type must be exactly "judgment".
- Do not include explanations outside JSON.
- Maximum {MAX_QUERIES_PER_ISSUE} queries per issue.

LEGAL ISSUES:
{issues}
"""


def _validate_judgment_queries(
    response: Any,
    issue_count: int,
) -> list[dict[str, Any]]:
    if not isinstance(response, dict):
        raise CaseAnalysisError(
            "Judgment query response must be a JSON object."
        )

    queries = response.get("queries")

    if not isinstance(queries, list):
        raise CaseAnalysisError(
            "Judgment query response must contain a queries list."
        )

    validated = []
    seen = set()
    issue_query_counts = {}

    for item in queries:
        if not isinstance(item, dict):
            continue

        issue_index = item.get("issue_index")
        query_text = item.get("query_text")
        query_type = item.get("query_type")

        if (
            not isinstance(issue_index, int)
            or isinstance(issue_index, bool)
            or issue_index < 0
            or issue_index >= issue_count
        ):
            continue

        if not isinstance(query_text, str):
            continue

        query_text = " ".join(query_text.split()).strip()

        if not query_text or len(query_text) > MAX_QUERY_LENGTH:
            continue

        if query_type != "judgment":
            continue

        normalized = (issue_index, query_text.casefold())

        if normalized in seen:
            continue

        current_count = issue_query_counts.get(issue_index, 0)

        if current_count >= MAX_QUERIES_PER_ISSUE:
            continue

        validated.append({
            "issue_index": issue_index,
            "query_text": query_text,
            "query_type": "judgment",
        })

        seen.add(normalized)
        issue_query_counts[issue_index] = current_count + 1

    return validated


def build_judgment_search_queries(
    issues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not isinstance(issues, list) or not issues:
        raise CaseAnalysisError(
            "At least one legal issue is required."
        )

    if len(issues) > MAX_ISSUES:
        raise CaseAnalysisError(
            f"A maximum of {MAX_ISSUES} legal issues is allowed."
        )

    for issue in issues:
        if not isinstance(issue, dict):
            raise CaseAnalysisError(
                "Every legal issue must be an object."
            )

        if not issue.get("issue_question"):
            raise CaseAnalysisError(
                "Every legal issue must contain an issue_question."
            )

    prompt = _build_judgment_query_prompt(issues)

    try:
        content = _call_groq(prompt)
        response = _extract_json(content)
    except CaseAnalysisError:
        raise
    except Exception as exc:
        raise CaseAnalysisError(
            f"Judgment query generation failed: {exc}"
        ) from exc

    return _validate_judgment_queries(response, len(issues))
