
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
import re
import time
import threading
from pathlib import Path
from datetime import datetime, timezone
from typing import Any

from dotenv import load_dotenv
from groq import Groq


GROQ_TPM_LIMIT = 8000
GROQ_MAX_COMPLETION_TOKENS = 3000

_groq_request_lock = threading.Lock()
_groq_remaining_tokens: int | None = None
_groq_token_reset_at = 0.0


def _parse_duration_seconds(value: Any) -> float | None:
    """Parse Groq reset durations such as '4.5s' or '1m2.3s'."""
    if value is None:
        return None

    text = str(value).strip().lower()
    matches = re.findall(r"(\d+(?:\.\d+)?)(ms|s|m)", text)

    if not matches:
        try:
            return max(float(text), 0.0)
        except ValueError:
            return None

    total = 0.0
    for amount, unit in matches:
        number = float(amount)
        if unit == "ms":
            total += number / 1000
        elif unit == "m":
            total += number * 60
        else:
            total += number

    return total


def _estimate_prompt_tokens(prompt: str) -> int:
    """Conservative character-based estimate."""
    return max(1, (len(prompt) + 2) // 3)


def _update_groq_budget(headers: Any) -> None:
    """Update local TPM state from Groq response or error headers."""
    global _groq_remaining_tokens, _groq_token_reset_at

    if not headers:
        return

    remaining = headers.get("x-ratelimit-remaining-tokens")
    reset = headers.get("x-ratelimit-reset-tokens")

    if remaining is not None:
        try:
            _groq_remaining_tokens = max(int(remaining), 0)
        except (TypeError, ValueError):
            pass

    reset_seconds = _parse_duration_seconds(reset)
    if reset_seconds is not None:
        _groq_token_reset_at = time.monotonic() + reset_seconds


def _wait_for_groq_budget(
    prompt: str,
    max_completion_tokens: int | None = None,
) -> None:
    """Wait only when the last provider-reported TPM budget is insufficient."""
    global _groq_remaining_tokens, _groq_token_reset_at

    completion_tokens = (
        GROQ_MAX_COMPLETION_TOKENS
        if max_completion_tokens is None
        else max_completion_tokens
    )
    required = _estimate_prompt_tokens(prompt) + completion_tokens

    if required > GROQ_TPM_LIMIT:
        raise CaseAnalysisError(
            "This AI request exceeds the configured Groq TPM budget. "
            "Reduce the chunk size or completion-token limit."
        )

    if _groq_remaining_tokens is None:
        return

    if _groq_remaining_tokens >= required:
        return

    wait_seconds = _groq_token_reset_at - time.monotonic()

    if wait_seconds > 0:
        logger.info(
            "Waiting %.1f seconds for Groq TPM budget reset "
            "(remaining=%s, estimated_required=%s)",
            wait_seconds,
            _groq_remaining_tokens,
            required,
        )
        time.sleep(wait_seconds + 0.5)

    _groq_remaining_tokens = None
    _groq_token_reset_at = 0.0


load_dotenv()

logger = logging.getLogger(__name__)

GROQ_MODEL = "openai/gpt-oss-20b"
MAX_INPUT_CHARS = 300000



GROQ_DAILY_APP_BUDGET = int(os.getenv("GROQ_DAILY_APP_BUDGET", "150000"))
GROQ_DAILY_WINDOW_SECONDS = 24 * 60 * 60
GROQ_USAGE_FILE = Path(__file__).resolve().parents[1] / ".groq_usage.json"
_groq_daily_budget_lock = threading.Lock()


def _load_groq_usage_events() -> list[dict[str, Any]]:
    """Load and validate this application's rolling 24-hour usage records."""
    if not GROQ_USAGE_FILE.exists():
        return []

    try:
        data = json.loads(GROQ_USAGE_FILE.read_text(encoding="utf-8"))
        events = data.get("events")

        if not isinstance(events, list):
            raise ValueError("Usage events must be a list")

        for event in events:
            if not isinstance(event, dict):
                raise ValueError("Invalid usage event")
            if not isinstance(event.get("timestamp"), (int, float)):
                raise ValueError("Invalid usage timestamp")
            if not isinstance(event.get("tokens"), int) or event["tokens"] < 0:
                raise ValueError("Invalid usage token count")

        return events
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        logger.error("Groq local usage file is unreadable: %s", exc)
        raise CaseAnalysisError(
            "Local Groq usage tracking is unavailable. "
            "Check the backend .groq_usage.json file before retrying."
        ) from exc


def _save_groq_usage_events(events: list[dict[str, Any]]) -> None:
    """Atomically save local usage records."""
    temporary_file = GROQ_USAGE_FILE.with_suffix(".tmp")
    try:
        temporary_file.write_text(
            json.dumps({"events": events}, separators=(",", ":")),
            encoding="utf-8",
        )
        temporary_file.replace(GROQ_USAGE_FILE)
    except OSError as exc:
        logger.error("Could not save Groq local usage: %s", exc)
        raise CaseAnalysisError(
            "Could not save local Groq usage tracking. "
            "AI requests are paused to protect the daily budget."
        ) from exc


def _get_recent_groq_usage(now: float | None = None) -> tuple[list[dict[str, Any]], int]:
    """Return unexpired usage events and their total token count."""
    current_time = time.time() if now is None else now
    cutoff = current_time - GROQ_DAILY_WINDOW_SECONDS
    events = [
        event for event in _load_groq_usage_events()
        if cutoff <= event["timestamp"] <= current_time + 60
    ]
    total_tokens = sum(event["tokens"] for event in events)
    return events, total_tokens


def _check_groq_daily_budget(
    prompt: str,
    max_completion_tokens: int | None = None,
) -> None:
    """Block requests whose conservative estimate would exceed the app budget."""
    with _groq_daily_budget_lock:
        events, used_tokens = _get_recent_groq_usage()
        completion_tokens = (
            GROQ_MAX_COMPLETION_TOKENS
            if max_completion_tokens is None
            else max_completion_tokens
        )
        estimated_request = (
            _estimate_prompt_tokens(prompt) + completion_tokens
        )

        if used_tokens + estimated_request > GROQ_DAILY_APP_BUDGET:
            raise CaseAnalysisError(
                "This application's local Groq 24-hour token budget is "
                "nearly exhausted. Wait for older usage to expire before "
                "starting another AI analysis."
            )


def _record_groq_usage(total_tokens: int) -> None:
    """Persist actual token usage reported by Groq."""
    if isinstance(total_tokens, bool) or not isinstance(total_tokens, int) or total_tokens < 0:
        raise CaseAnalysisError("Groq returned invalid token usage information")

    with _groq_daily_budget_lock:
        events, _ = _get_recent_groq_usage()
        events.append({"timestamp": time.time(), "tokens": total_tokens})
        _save_groq_usage_events(events)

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


def _call_groq(
    prompt: str,
    max_completion_tokens: int | None = None,
) -> str:
    """Call Groq using provider-reported token budget and reset headers."""

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise CaseAnalysisError("GROQ_API_KEY is not configured")

    client = Groq(api_key=api_key)
    completion_tokens = (
        GROQ_MAX_COMPLETION_TOKENS
        if max_completion_tokens is None
        else max_completion_tokens
    )
    if (
        isinstance(completion_tokens, bool)
        or not isinstance(completion_tokens, int)
        or completion_tokens < 1
        or completion_tokens >= GROQ_TPM_LIMIT
    ):
        raise CaseAnalysisError("Invalid per-request Groq completion-token limit.")

    for attempt in range(3):
        try:
            # Serialize calls so both AI stages share one local TPM view.
            with _groq_request_lock:
                if max_completion_tokens is None:
                    _check_groq_daily_budget(prompt)
                    _wait_for_groq_budget(prompt)
                else:
                    _check_groq_daily_budget(prompt, completion_tokens)
                    _wait_for_groq_budget(prompt, completion_tokens)

                raw_response = client.chat.completions.with_raw_response.create(
                    model=GROQ_MODEL,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0,
                    reasoning_effort="low",
                    include_reasoning=False,
                    max_completion_tokens=completion_tokens,
                )

                _update_groq_budget(raw_response.headers)
                response = raw_response.parse()
                usage = getattr(response, "usage", None)
                total_tokens = getattr(usage, "total_tokens", None)
                if total_tokens is None:
                    raise CaseAnalysisError(
                        "Groq response did not include token usage information."
                    )
                _record_groq_usage(total_tokens)

            content = response.choices[0].message.content

            if not content:
                raise CaseAnalysisError("AI returned an empty response")

            return content

        except CaseAnalysisError:
            raise

        except Exception as exc:
            status_code = getattr(exc, "status_code", None)
            error_text = str(exc).lower()

            is_daily_quota = (
                "tokens per day" in error_text
                or "tpd" in error_text
            )

            is_rate_limit = (
                status_code == 429
                or (
                    status_code == 413
                    and (
                        "tokens per minute" in error_text
                        or "rate_limit_exceeded" in error_text
                    )
                )
            )

            # Daily quota exhaustion cannot be fixed by short retries.
            if is_daily_quota:
                logger.error(
                    "Groq daily token quota exhausted; stopping retries."
                )
                raise CaseAnalysisError(
                    "Groq daily token quota exhausted. "
                    "Wait for the provider's daily reset before retrying."
                ) from exc

            if is_rate_limit and attempt < 2:
                response_obj = getattr(exc, "response", None)
                headers = getattr(response_obj, "headers", {}) or {}

                with _groq_request_lock:
                    _update_groq_budget(headers)

                wait_seconds = (
                    _parse_duration_seconds(headers.get("retry-after"))
                    or _parse_duration_seconds(
                        headers.get("x-ratelimit-reset-tokens")
                    )
                    or (10 * (2 ** attempt))
                )

                wait_seconds = min(max(wait_seconds, 1.0), 120.0)

                logger.warning(
                    "Groq rate limit reached. Retry %s/2 after %.1f seconds.",
                    attempt + 1,
                    wait_seconds,
                )

                time.sleep(wait_seconds + 0.5)
                continue

            logger.error(
                "Groq case analysis failed: %s - %s",
                type(exc).__name__,
                exc,
            )

            if is_rate_limit:
                raise CaseAnalysisError(
                    "Groq rate limit persisted after retries. "
                    "The provider budget may be in use by other requests; "
                    "please retry after the reset window."
                ) from exc

            raise CaseAnalysisError("Groq AI analysis failed") from exc

    raise CaseAnalysisError("Groq AI analysis failed")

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
    if fact is None:
        fact = item.get("fact_text")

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
    if event is None:
        event = item.get("event_description")

    if not isinstance(event, str) or not event.strip():
        raise CaseAnalysisError(
            "AI returned an event without valid text"
        )

    date = _normalize_null(item.get("date"))
    if date is None:
        date = _normalize_null(item.get("event_date"))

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
    if claim is None:
        claim = item.get("claim_text")
    claim_type = _normalize_null(item.get("type"))
    if claim_type is None:
        claim_type = _normalize_null(item.get("claim_type"))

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

    if summary is None:
        summary = ""
    elif not isinstance(summary, str):
        raise CaseAnalysisError(
            f"AI summary must be a string; received {type(summary).__name__}: {str(summary)[:500]}"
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


def _split_case_text_into_chunks(
    text: str,
    chunk_size: int = 2000,
) -> list[str]:
    chunks = []
    start = 0

    while start < len(text):
        end = min(start + chunk_size, len(text))

        if end < len(text):
            boundary = text.rfind("\n", start, end)
            if boundary <= start + chunk_size // 2:
                boundary = text.rfind(" ", start, end)
            if boundary > start + chunk_size // 2:
                end = boundary + 1

        chunks.append(text[start:end])
        start = end

    if "".join(chunks) != text:
        raise CaseAnalysisError("Case text chunking failed")

    return chunks


def analyze_case_text(case_text: str) -> dict[str, Any]:
    if not isinstance(case_text, str):
        raise CaseAnalysisError("Case text must be a string")

    case_text = case_text.strip()

    if not case_text:
        raise CaseAnalysisError("Case text is empty")

    if len(case_text) > MAX_INPUT_CHARS:
        raise CaseAnalysisError("Case text is too large")

    chunks = _split_case_text_into_chunks(case_text)

    if len(chunks) == 1:
        prompt = _build_prompt(chunks[0])
        response_text = _call_groq(prompt)
        result = _extract_json(response_text)
        return _validate_result(result)

    logger.info(
        "Processing case analysis in %s chunks (%s characters)",
        len(chunks),
        len(case_text),
    )

    chunk_results = []

    for index, chunk in enumerate(chunks, start=1):
        logger.info(
            "Analyzing case chunk %s/%s (%s characters)",
            index,
            len(chunks),
            len(chunk),
        )

        prompt = _build_prompt(chunk)
        response_text = _call_groq(prompt)
        result = _extract_json(response_text)
        try:
            validated_chunk = _validate_result(result)
        except CaseAnalysisError as exc:
            if "party without a valid name" not in str(exc):
                raise

            parties = result.get("parties", [])
            if not isinstance(parties, list):
                raise

            valid_parties = [
                item for item in parties
                if isinstance(item, dict)
                and isinstance(item.get("name"), str)
                and item["name"].strip()
            ]

            logger.warning(
                "Skipping %s invalid party entries in case chunk %s/%s",
                len(parties) - len(valid_parties),
                index,
                len(chunks),
            )

            result["parties"] = valid_parties
            validated_chunk = _validate_result(result)

        chunk_results.append(validated_chunk)

    merged = {
        "summary": " ".join(
            item["summary"].strip()
            for item in chunk_results
            if item.get("summary")
        )[:8000],
        "parties": [],
        "facts": [],
        "events": [],
        "claims": [],
    }

    for key in ("parties", "facts", "events", "claims"):
        seen = set()

        for result in chunk_results:
            for item in result.get(key, []):
                fingerprint = json.dumps(
                    item,
                    sort_keys=True,
                    ensure_ascii=False,
                    default=str,
                )

                if fingerprint not in seen:
                    seen.add(fingerprint)
                    merged[key].append(item)

    return _validate_result(merged)
