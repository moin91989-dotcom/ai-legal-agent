import json
from typing import Any

from services.case_analysis import (
    CaseAnalysisError,
    _call_groq,
    _extract_json,
)


MAX_JUDGMENT_CHARS = 500000
CHUNK_SIZE = 16000
JUDGMENT_COMPLETION_TOKENS = 1000
JUDGMENT_MERGE_COMPLETION_TOKENS = 1200
MAX_LIST_ITEMS = 30


JSON_REPAIR_MAX_CHARS = 6000


def _request_json_analysis(
    prompt: str,
    max_completion_tokens: int,
    failure_message: str,
) -> dict:
    """Request JSON once, then make one compact repair attempt if parsing fails."""
    response = _call_groq(
        prompt,
        max_completion_tokens=max_completion_tokens,
    )

    try:
        parsed = _extract_json(response)
        if isinstance(parsed, dict):
            return parsed
        raise ValueError("AI response was not a JSON object.")
    except Exception:
        pass

    invalid_output = str(response)[-JSON_REPAIR_MAX_CHARS:]

    repair_prompt = f"""
Repair the following AI response into ONE valid JSON object.
Do not perform new research or add facts.
Preserve only information already present in the response.
Use empty strings or empty arrays for missing fields.
Return ONLY valid JSON. No Markdown or explanation.

Required exact keys:
summary, legal_issues, parties_arguments, court_reasoning,
holding, legal_principles, relevant_paragraphs.

INVALID RESPONSE TO REPAIR:
{invalid_output}
"""

    # One compact retry; do not resend the full judgment.
    retry_response = _call_groq(
        repair_prompt,
        max_completion_tokens=max_completion_tokens,
    )

    try:
        parsed = _extract_json(retry_response)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    raise CaseAnalysisError(
        f"{failure_message} after one JSON repair attempt."
    )

def _split_judgment_into_chunks(
    judgment_text: str,
    chunk_size: int = CHUNK_SIZE,
) -> list[str]:
    """Split judgment text without dropping any characters."""
    if chunk_size < 1:
        raise ValueError("Chunk size must be positive.")

    chunks = []
    start = 0
    text_length = len(judgment_text)

    while start < text_length:
        end = min(start + chunk_size, text_length)

        if end < text_length:
            boundary = judgment_text.rfind("\n", start + chunk_size // 2, end)
            if boundary == -1:
                boundary = judgment_text.rfind(" ", start + chunk_size // 2, end)
            if boundary > start:
                end = boundary + 1

        chunk = judgment_text[start:end]
        if chunk:
            chunks.append(chunk)

        start = end

    return chunks



def _validate_analysis(data: dict[str, Any], require_summary: bool = True) -> dict[str, str]:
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
                raise CaseAnalysisError(
                    f"Too many items in analysis field: {field} "
                    f"(maximum {MAX_LIST_ITEMS})."
                )

            if any(
                not isinstance(item, str) or not item.strip()
                for item in value
            ):
                raise CaseAnalysisError(
                    f"Invalid list item in analysis field: {field}"
                )

            value = [item.strip() for item in value]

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

    if require_summary and not result["summary"]:
        raise CaseAnalysisError(
            "AI analysis did not provide a judgment summary."
        )

    return result


def _analyze_single_chunk(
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
   A party's allegation, submission, or assertion is NOT an established fact
   unless the court expressly accepts or finds it to be true.
4. Identify the actual holding separately from observations.
5. Distinguish binding legal principles from incidental observations
   wherever the judgment supports that distinction.
6. If information is missing, return an empty string or empty list for that field. ALWAYS provide a concise summary based only on the supplied judgment text, even when the text contains limited information.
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
        parsed = _request_json_analysis(
            prompt,
            max_completion_tokens=JUDGMENT_COMPLETION_TOKENS,
            failure_message="AI returned an invalid judgment analysis object",
        )
        return _validate_analysis(parsed, require_summary=False)

    except CaseAnalysisError:
        raise

    except Exception as exc:
        raise CaseAnalysisError(
            f"Judgment analysis failed: {str(exc)[:500]}"
        ) from exc


def analyze_judgment(
    judgment_text: str,
    court: str,
    title: str = "",
    citation: str = "",
) -> dict[str, str]:
    """Analyze short or long judgments without silently truncating text."""
    if not isinstance(judgment_text, str):
        raise CaseAnalysisError("Judgment text must be a string.")

    judgment_text = judgment_text.strip()

    if len(judgment_text) < 200:
        raise CaseAnalysisError("Judgment text is insufficient for analysis.")

    if len(judgment_text) > MAX_JUDGMENT_CHARS:
        raise CaseAnalysisError(
            f"Judgment exceeds the current analysis limit of {MAX_JUDGMENT_CHARS} characters."
        )

    chunks = _split_judgment_into_chunks(judgment_text)

    if len(chunks) == 1:
        result = _analyze_single_chunk(
            judgment_text=chunks[0],
            court=court,
            title=title,
            citation=citation,
        )
        if not result["summary"]:
            raise CaseAnalysisError(
                "AI returned an empty judgment summary."
            )
        return result

    chunk_analyses = []

    for index, chunk in enumerate(chunks, start=1):
        result = _analyze_single_chunk(
            judgment_text=chunk,
            court=court,
            title=title,
            citation=citation,
        )
        chunk_analyses.append({
            "chunk_number": index,
            "analysis": result,
        })

    for item in chunk_analyses:
        analysis = item["analysis"]
        print(
            "DEBUG CHUNK",
            item["chunk_number"],
            "SUMMARY:", repr(analysis.get("summary")),
            "ISSUES:", repr(analysis.get("legal_issues")),
            "REASONING:", repr(analysis.get("court_reasoning")),
            "HOLDING:", repr(analysis.get("holding")),
        )

    merge_prompt = f"""You are consolidating analyses of different parts of ONE Pakistani court judgment.

COURT: {court}
TITLE: {title or "Not provided"}
CITATION: {citation or "Not provided"}

The following are AI analyses of consecutive chunks from the same judgment.
Combine them into ONE coherent analysis of the complete judgment.

STRICT RULES:
1. Use ONLY information present in these chunk analyses.
2. Do not invent facts, arguments, laws, citations or quotations.
3. Do not treat an argument in one chunk as a court finding.
   A party's allegation or submission must not be presented as an established
   fact unless the court expressly accepts or finds it to be true.
4. Distinguish the final holding from observations.
5. Remove repeated issues and principles.
6. Preserve paragraph references only when provided.
7. If information is missing, return an empty string or list for that field. However, ALWAYS write a concise overall summary of the complete judgment using the available chunk analyses. Never leave the summary field empty.
8. Do not provide a new legal opinion or final legal determination.

Return ONLY JSON with exact keys:
summary, legal_issues, parties_arguments, court_reasoning, holding, legal_principles, relevant_paragraphs.

CHUNK ANALYSES:
{json.dumps(chunk_analyses, ensure_ascii=False)}
"""

    try:
        parsed = _request_json_analysis(
            merge_prompt,
            max_completion_tokens=JUDGMENT_MERGE_COMPLETION_TOKENS,
            failure_message="AI returned an invalid consolidated analysis",
        )
        return _validate_analysis(parsed)

    except CaseAnalysisError:
        raise
    except Exception as exc:
        raise CaseAnalysisError(
            f"Judgment consolidation failed: {str(exc)[:500]}"
        ) from exc
