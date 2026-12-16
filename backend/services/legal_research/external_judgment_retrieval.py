import hashlib
from datetime import date, datetime, timezone
from urllib.parse import urlparse

from models.judgment import Judgment
from services.legal_research.pakistan_case_law_mcp import get_case


SOURCE_NAME = "Pakistan Case Law MCP"
MIN_JUDGMENT_TEXT_LENGTH = 200


def _parse_decision_date(value):
    if not isinstance(value, str) or not value.strip():
        return None

    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def _normalize_judges(value):
    if isinstance(value, list):
        names = [str(name).strip() for name in value if str(name).strip()]
        return ", ".join(names) or None

    if isinstance(value, str):
        return value.strip() or None

    return None


def _valid_source_url(value):
    if not isinstance(value, str):
        return False

    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def retrieve_and_persist_external_judgment(db, external_case_id):
    """
    Retrieve a complete external judgment through Pakistan Case Law MCP
    and persist it in the existing Judgment table.

    The caller owns the database transaction and must commit or rollback.
    Retrieved judgments remain unverified.
    """

    if (
        not isinstance(external_case_id, int)
        or isinstance(external_case_id, bool)
        or external_case_id <= 0
    ):
        return {
            "success": False,
            "status": "invalid_case_id",
            "reason": "External case ID must be a positive integer.",
        }

    cached_judgment = (
        db.query(Judgment)
        .filter(Judgment.external_case_id == external_case_id)
        .first()
    )

    if (
        cached_judgment is not None
        and cached_judgment.source_name == SOURCE_NAME
        and cached_judgment.retrieval_status == "downloaded"
        and isinstance(cached_judgment.judgment_text, str)
        and len(cached_judgment.judgment_text.strip()) >= MIN_JUDGMENT_TEXT_LENGTH
    ):
        return {
            "success": True,
            "status": "cached",
            "judgment_id": cached_judgment.id,
            "text_length": len(cached_judgment.judgment_text),
            "reason": "Complete judgment already exists in the database.",
        }

    response = get_case(external_case_id, section="full")

    if not isinstance(response, dict):
        return {
            "success": False,
            "status": "invalid_response",
            "reason": "MCP returned an invalid response.",
        }

    response_id = response.get("id")
    if (
        not isinstance(response_id, int)
        or isinstance(response_id, bool)
        or response_id != external_case_id
    ):
        return {
            "success": False,
            "status": "case_id_mismatch",
            "reason": "MCP response ID is missing, invalid, or does not match the requested case.",
        }

    body_text = response.get("body_text")

    if not isinstance(body_text, str):
        return {
            "success": False,
            "status": "missing_full_text",
            "reason": "MCP response does not contain body_text.",
        }

    body_text = body_text.strip()

    if len(body_text) < MIN_JUDGMENT_TEXT_LENGTH:
        return {
            "success": False,
            "status": "insufficient_full_text",
            "reason": "Retrieved judgment text is too short.",
        }

    if response.get("body_truncated") is not False:
        return {
            "success": False,
            "status": "incomplete_full_text",
            "reason": "MCP did not confirm that the judgment body is complete.",
        }

    title = response.get("title")
    court = response.get("court")
    source_url = response.get("url")

    if not isinstance(title, str) or not title.strip():
        return {
            "success": False,
            "status": "missing_title",
            "reason": "Judgment title is missing.",
        }

    if not isinstance(court, str) or not court.strip():
        return {
            "success": False,
            "status": "missing_court",
            "reason": "Judgment court is missing.",
        }

    if not _valid_source_url(source_url):
        return {
            "success": False,
            "status": "invalid_source_url",
            "reason": "Judgment source URL is missing or invalid.",
        }

    source_url = source_url.strip()
    content_hash = hashlib.sha256(body_text.encode("utf-8")).hexdigest()
    retrieved_at = datetime.now(timezone.utc)

    existing_by_hash = (
        db.query(Judgment)
        .filter(Judgment.content_hash == content_hash)
        .first()
    )

    if existing_by_hash is not None and existing_by_hash is not cached_judgment:
        return {
            "success": True,
            "status": "duplicate",
            "judgment_id": existing_by_hash.id,
            "reason": "Identical judgment text already exists.",
        }

    existing_by_url = (
        db.query(Judgment)
        .filter(Judgment.source_url == source_url)
        .first()
    )

    if existing_by_url is not None and existing_by_url is not cached_judgment:
        existing_external_id = existing_by_url.external_case_id

        if (
            existing_external_id is not None
            and existing_external_id != external_case_id
        ):
            return {
                "success": False,
                "status": "external_case_id_conflict",
                "judgment_id": existing_by_url.id,
                "reason": (
                    "Source URL is already linked to a different external case ID."
                ),
            }

        if existing_by_url.judgment_text:
            return {
                "success": False,
                "status": "source_conflict",
                "judgment_id": existing_by_url.id,
                "reason": "Source URL already belongs to a judgment with different text.",
            }

        judgment = existing_by_url
    elif cached_judgment is not None:
        judgment = cached_judgment
    elif existing_by_url is not None:
        judgment = existing_by_url
    else:
        judgment = Judgment()

    judgment.external_case_id = external_case_id
    judgment.title = title.strip()[:500]
    judgment.citation = (
        str(response["citation"]).strip()[:255]
        if response.get("citation")
        else None
    )
    judgment.case_number = (
        str(response["case_no"]).strip()
        if response.get("case_no")
        else None
    )
    judgment.court = court.strip()[:255]
    judgment.judges = _normalize_judges(response.get("judges"))
    judgment.bench = (
        str(response["author"]).strip()
        if response.get("author")
        else None
    )
    judgment.decision_date = _parse_decision_date(response.get("date"))
    judgment.judgment_text = body_text
    judgment.retrieval_status = "downloaded"
    judgment.retrieval_attempts = (judgment.retrieval_attempts or 0) + 1
    judgment.retrieval_error = None
    judgment.retrieved_at = retrieved_at
    judgment.source_url = source_url
    judgment.source_name = SOURCE_NAME
    judgment.verification_status = (
        judgment.verification_status or "unverified"
    )
    judgment.content_hash = content_hash

    with db.begin_nested():
        db.add(judgment)
        db.flush()

    return {
        "success": True,
        "status": "downloaded",
        "judgment_id": judgment.id,
        "content_hash": content_hash,
        "text_length": len(body_text),
    }