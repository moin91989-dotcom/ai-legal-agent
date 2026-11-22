import json
from typing import Any

from services.case_analysis import (
    CaseAnalysisError,
    _call_groq,
    _extract_json,
)


MAX_JUDGMENT_CHARS = 100000
MAX_LIST_ITEMS = 30


def _validate_analysis(data: dict[str, Any]) -> dict[str, str]:
    """Validate and normalize AI judgment analysis output."""

    fields = [
        "summary",
        "legal_issues",
        "parties_arguments",
        "court_reasoning",
        "holding",
        "legal_principles",
        "relevant_paragraphs",
    ]

    result = {}

    for field in fields:
        value = data.get(field)

        if isinstance(value, str):
            result[field] = value.strip()

        elif isinstance(value, list):
            if len(value) > MAX_LIST_ITEMS:
                value = value[:MAX_LIST_ITEMS]

            result[field] = json.dumps(
                value,
                ensure_ascii=False,
            )

        elif value is None:
            result[field] = ""

        else:
            raise CaseAnalysisError(
                f"Invalid analysis field: {field}"
            )

    if not result["summary"]:
        raise CaseAnalysisError(
            "AI analysis did not provide a judgment summary."
        )

    return result


def analyze_judgment(
    judgment_text: str,
    court: str,
    title: str = "",
    citation: str = "",
) -> dict[str, str]:
    """
    Analyze a Pakistani court judgment.

    Works independently of court-specific portals.
    """

    if not isinstance(judgment_text, str):
        raise CaseAnalysisError("Judgment text must be a string.")

    judgment_text = judgment_text.strip()

    if len(judgment_text) < 200:
        raise CaseAnalysisError(
            "Judgment text is insufficient for analysis."
        )

    if len(judgment_text) > MAX_JUDGMENT_CHARS:
        raise CaseAnalysisError(
            "Judgment exceeds the current analysis limit of "
            f"{MAX_JUDGMENT_CHARS} characters."
        )

    if not isinstance(court, str) or not court.strip():
        raise CaseAnalysisError("Court name is required.")

    prompt = f"""
You are a careful Pakistani legal research assistant.

Analyze the supplied court judgment using ONLY its text.

COURT: {court}
TITLE: {title or "Not provided"}
CITATION: {citation or "Not provided"}

STRICT RULES:
1. Never invent facts, laws, citations, arguments or quotations.
2. Do not use external legal knowledge to fill missing information.
3. Distinguish the parties' arguments from the court's findings.
4. Identify the actual holding separately from observations.
5. Distinguish binding legal principles from incidental observations
   wherever the judgment supports that distinction.
6. If information is missing, return an empty string or empty list.
7. Do not provide a new legal opinion or decide a different case.
8. Preserve paragraph references only when identifiable in the text.
9. Treat this as research assistance, not a final legal determination.

Return ONLY one valid JSON object with these exact keys:

{{
  "summary": "Concise judgment summary",
  "legal_issues": ["Issue 1"],
  "parties_arguments": ["Arguments identified in the judgment"],
  "court_reasoning": "Explanation of the court's reasoning",
  "holding": "Final decision or holding",
  "legal_principles": ["Principle 1"],
  "relevant_paragraphs": ["Paragraph references with brief descriptions"]
}}

JUDGMENT TEXT:
{judgment_text}
"""

    try:
        response = _call_groq(prompt)
        parsed = _extract_json(response)

        if not isinstance(parsed, dict):
            raise CaseAnalysisError(
                "AI returned an invalid judgment analysis object."
            )

        return _validate_analysis(parsed)

    except CaseAnalysisError:
        raise

    except Exception as exc:
        raise CaseAnalysisError(
            f"Judgment analysis failed: {str(exc)[:500]}"
        ) from exc
