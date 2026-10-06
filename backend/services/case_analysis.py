
"""
AI case-understanding service.

This module understands and structures factual information
from supplied case documents.

It does not:
- perform legal research
- provide legal advice
- predict case outcomes
- invent missing facts
"""

import json
import logging
import os
from typing import Any

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

logger = logging.getLogger(__name__)

GROQ_MODEL = "openai/gpt-oss-20b"
MAX_INPUT_CHARS = 50000


class CaseAnalysisError(Exception):
    """Raised when AI case analysis cannot be completed safely."""


def _build_prompt(case_text: str) -> str:
    """Build prompt for factual case extraction with source tracking."""

    return f"""
Extract factual case information from the supplied case documents.

IMPORTANT RULES:
- Use ONLY information explicitly stated in the documents.
- Do NOT invent facts, parties, dates, events, claims, or sources.
- Do NOT provide legal advice.
- Do NOT make legal conclusions.
- Do NOT predict the case outcome.
- Preserve allegations as allegations when the document presents them that way.
- If information is unknown, use null.
- Keep each item concise.
- Every party, fact, event, and claim must include its source document.
- Use the exact document filename provided in the document header.
- Include a short source_snippet copied or closely extracted from the relevant text.
- Include page_number only when the page marker is explicitly available.
- Include extraction_confidence as a number from 0 to 1.
- Return ONLY valid JSON.
- Do not return Markdown.
- Do not wrap JSON inside ```.

DOCUMENT FORMAT:
Each document begins with:
--- DOCUMENT: filename ---
Pages are marked like:
[PAGE 1]
text...
[PAGE 2]
text...

Return exactly this JSON structure:

{{
  "summary": "short factual summary",

  "parties": [
    {{
      "name": "party name",
      "role": "plaintiff/defendant/petitioner/respondent/other/null",
      "source_document": "exact filename or null",
      "source_snippet": "short supporting text or null",
      "page_number": 1,
      "confidence": 0.95
    }}
  ],

  "facts": [
    {{
      "fact": "factual statement",
      "source_document": "exact filename or null",
      "source_snippet": "short supporting text or null",
      "page_number": 1,
      "confidence": 0.95
    }}
  ],

  "events": [
    {{
      "date": "YYYY-MM-DD or null",
      "event": "event description",
      "source_document": "exact filename or null",
      "source_snippet": "short supporting text or null",
      "page_number": 1,
      "confidence": 0.95
    }}
  ],

  "claims": [
    {{
      "claim": "claim, defence, or allegation explicitly stated",
      "type": "claim/defence/allegation/other/null",
      "source_document": "exact filename or null",
      "source_snippet": "short supporting text or null",
      "page_number": 1,
      "confidence": 0.95
    }}
  ]
}}

CASE DOCUMENTS:
{case_text}
""".strip()


def _call_groq(prompt: str) -> str:
    """Call the Groq model exactly once."""

    try:
        api_key = os.getenv("GROQ_API_KEY")

        if not api_key:
            raise CaseAnalysisError(
                "GROQ_API_KEY is not configured"
            )

        client = Groq(api_key=api_key)

        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            temperature=0,
            reasoning_effort="low",
            include_reasoning=False,
            max_completion_tokens=8192,
            
        )

       
        content = response.choices[0].message.content

        
        if not content:
            raise CaseAnalysisError(
                "AI returned an empty response"
            )

        return content

    except CaseAnalysisError:
        raise

    except Exception as exc:
        logger.error(
            "Groq case analysis failed: %s - %s",
            type(exc).__name__,
            str(exc),
        )

        raise CaseAnalysisError(
            "Groq AI analysis failed"
        ) from exc


def _normalize_null(value: Any) -> Any:
    """Convert common textual null values into Python None."""

    if isinstance(value, str):
        if value.strip().lower() in {
            "null",
            "none",
            "unknown",
            "n/a",
        }:
            return None

    return value


def _extract_json(content: str) -> dict[str, Any]:
    """Parse the AI response as a JSON object."""

    cleaned = content.strip()

    if cleaned.startswith("```") and cleaned.endswith("```"):
        lines = cleaned.splitlines()

        if len(lines) >= 3:
            cleaned = "\n".join(lines[1:-1]).strip()

    try:
        result = json.loads(cleaned)

    except json.JSONDecodeError as exc:
        print("\n========== AI RAW RESPONSE ==========")
        print(content)
        print("========== END AI RAW RESPONSE ==========\n")
        raise CaseAnalysisError(
            "AI returned invalid JSON"
        ) from exc

    if not isinstance(result, dict):
        raise CaseAnalysisError(
            "AI returned an invalid analysis structure"
        )

    return result


def _validate_confidence(value: Any) -> float | None:
    """Validate AI confidence score."""

    if value is None:
        return None

    if isinstance(value, bool):
        raise CaseAnalysisError(
            "AI returned an invalid confidence value"
        )

    if isinstance(value, (int, float)):
        confidence = float(value)

        if 0 <= confidence <= 1:
            return confidence

    raise CaseAnalysisError(
        "AI returned an invalid confidence value"
    )


def _validate_page_number(value: Any) -> int | None:
    """Validate optional page number."""

    value = _normalize_null(value)

    if value is None:
        return None

    if isinstance(value, bool):
        raise CaseAnalysisError(
            "AI returned an invalid page number"
        )

    if isinstance(value, int) and value > 0:
        return value

    raise CaseAnalysisError(
        "AI returned an invalid page number"
    )


def _validate_source_document(value: Any) -> str | None:
    """Validate source document filename."""

    value = _normalize_null(value)

    if value is None:
        return None

    if not isinstance(value, str):
        raise CaseAnalysisError(
            "AI returned an invalid source document"
        )

    value = value.strip()

    return value if value else None


def _validate_source_snippet(value: Any) -> str | None:
    """Validate source snippet."""

    value = _normalize_null(value)

    if value is None:
        return None

    if not isinstance(value, str):
        raise CaseAnalysisError(
            "AI returned an invalid source snippet"
        )

    value = value.strip()

    return value if value else None


def _validate_party(item: Any) -> dict[str, Any]:
    """Validate one party object."""

    if not isinstance(item, dict):
        raise CaseAnalysisError(
            "AI returned an invalid party object"
        )

    name = item.get("name")
    role = _normalize_null(item.get("role"))

    if not isinstance(name, str) or not name.strip():
        raise CaseAnalysisError(
            "AI returned a party without a valid name"
        )

    if role is not None and not isinstance(role, str):
        raise CaseAnalysisError(
            "AI returned an invalid party role"
        )

    return {
        "name": name.strip(),
        "role": role,
        "description": None,
        "source_document": _validate_source_document(
            item.get("source_document")
        ),
        "source_snippet": _validate_source_snippet(
            item.get("source_snippet")
        ),
        "page_number": _validate_page_number(
            item.get("page_number")
        ),
        "confidence": _validate_confidence(
            item.get("confidence")
        ),
    }


def _validate_fact(item: Any) -> dict[str, Any]:
    """Validate one fact object."""

    if not isinstance(item, dict):
        raise CaseAnalysisError(
            "AI returned an invalid fact object"
        )

    fact = item.get("fact")

    if not isinstance(fact, str) or not fact.strip():
        raise CaseAnalysisError(
            "AI returned a fact without valid text"
        )

    return {
        "fact_text": fact.strip(),
        "fact_type": None,
        "source_document": _validate_source_document(
            item.get("source_document")
        ),
        "source_snippet": _validate_source_snippet(
            item.get("source_snippet")
        ),
        "page_number": _validate_page_number(
            item.get("page_number")
        ),
        "confidence": _validate_confidence(
            item.get("confidence")
        ),
    }


def _validate_event(item: Any) -> dict[str, Any]:
    """Validate one event object."""

    if not isinstance(item, dict):
        raise CaseAnalysisError(
            "AI returned an invalid event object"
        )

    event = item.get("event")

    if not isinstance(event, str) or not event.strip():
        raise CaseAnalysisError(
            "AI returned an event without valid text"
        )

    date = _normalize_null(item.get("date"))

    if date is not None and not isinstance(date, str):
        raise CaseAnalysisError(
            "AI returned an invalid event date"
        )

    return {
        "event_date": date,
        "event_description": event.strip(),
        "source_document": _validate_source_document(
            item.get("source_document")
        ),
        "source_snippet": _validate_source_snippet(
            item.get("source_snippet")
        ),
        "page_number": _validate_page_number(
            item.get("page_number")
        ),
        "confidence": _validate_confidence(
            item.get("confidence")
        ),
    }


def _validate_claim(item: Any) -> dict[str, Any]:
    """Validate one claim object."""

    if not isinstance(item, dict):
        raise CaseAnalysisError(
            "AI returned an invalid claim object"
        )

    claim = item.get("claim")
    claim_type = _normalize_null(item.get("type"))

    if not isinstance(claim, str) or not claim.strip():
        raise CaseAnalysisError(
            "AI returned a claim without valid text"
        )

    if claim_type is not None and not isinstance(claim_type, str):
        raise CaseAnalysisError(
            "AI returned an invalid claim type"
        )

    return {
        "claim_text": claim.strip(),
        "claim_type": claim_type,
        "source_document": _validate_source_document(
            item.get("source_document")
        ),
        "source_snippet": _validate_source_snippet(
            item.get("source_snippet")
        ),
        "page_number": _validate_page_number(
            item.get("page_number")
        ),
        "confidence": _validate_confidence(
            item.get("confidence")
        ),
    }


def _validate_result(result: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize the complete AI result."""

    required_keys = [
        "summary",
        "parties",
        "facts",
        "events",
        "claims",
    ]

    for key in required_keys:
        if key not in result:
            raise CaseAnalysisError(
                f"AI analysis is missing required field: {key}"
            )

    summary = result["summary"]

    if not isinstance(summary, str):
        raise CaseAnalysisError(
            "AI summary must be a string"
        )

    parties = result["parties"]
    facts = result["facts"]
    events = result["events"]
    claims = result["claims"]

    if not isinstance(parties, list):
        raise CaseAnalysisError(
            "AI parties field must be a list"
        )

    if not isinstance(facts, list):
        raise CaseAnalysisError(
            "AI facts field must be a list"
        )

    if not isinstance(events, list):
        raise CaseAnalysisError(
            "AI events field must be a list"
        )

    if not isinstance(claims, list):
        raise CaseAnalysisError(
            "AI claims field must be a list"
        )

    validated_parties = [
        _validate_party(item)
        for item in parties
    ]

    validated_facts = [
        _validate_fact(item)
        for item in facts
    ]

    validated_events = [
        _validate_event(item)
        for item in events
    ]

    validated_claims = [
        _validate_claim(item)
        for item in claims
    ]

    return {
        "summary": summary.strip(),
        "parties": validated_parties,
        "facts": validated_facts,
        "events": validated_events,
        "claims": validated_claims,
    }


def analyze_case_text(case_text: str) -> dict[str, Any]:
    """
    Analyze extracted case text using the Groq model.

    The function performs one AI call and strictly validates
    the returned structure.
    """

    if not isinstance(case_text, str):
        raise CaseAnalysisError(
            "Case text must be a string"
        )

    case_text = case_text.strip()

    if not case_text:
        raise CaseAnalysisError(
            "Case text is empty"
        )

    if len(case_text) > MAX_INPUT_CHARS:
        raise CaseAnalysisError(
            "Case text is too large for the current analysis configuration"
        )

    prompt = _build_prompt(case_text)

    response_text = _call_groq(prompt)

    result = _extract_json(response_text)

    return _validate_result(result)
