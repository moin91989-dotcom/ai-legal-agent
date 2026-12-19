import re
from itertools import combinations

from sqlalchemy.orm import Session

from models.case_contradiction import CaseContradiction
from models.case_event import CaseEvent
from models.case_fact import CaseFact
from models.document import Document


_NUMBER_PATTERN = re.compile(
    r"(?<![A-Za-z])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![A-Za-z])"
)


def _normalize_text(value):
    if not value:
        return ""
    return " ".join(value.casefold().split())


def _numeric_signature(value):
    """Return a normalized text template and its numeric values."""
    if not value:
        return None

    matches = list(_NUMBER_PATTERN.finditer(value))
    if not matches:
        return None

    values = []
    for match in matches:
        try:
            values.append(float(match.group(0).replace(",", "")))
        except ValueError:
            return None

    # Avoid treating ordinary calendar years as financial discrepancies.
    if any(1900 <= number <= 2100 for number in values):
        return None

    template = _NUMBER_PATTERN.sub("<number>", value)
    template = _normalize_text(template)

    if not template:
        return None

    return template, tuple(values)


def _source_document_names(db, case_id):
    documents = (
        db.query(Document)
        .filter(
            Document.case_id == case_id,
            Document.is_deleted == False,
        )
        .all()
    )
    return {item.id: item.filename for item in documents}


def _existing_keys(db, case_id, analysis_run_id):
    records = (
        db.query(CaseContradiction)
        .filter(
            CaseContradiction.case_id == case_id,
            CaseContradiction.ai_analysis_run_id == analysis_run_id,
        )
        .all()
    )

    return {
        (
            item.conflict_type,
            item.source_a_type,
            item.source_a_record_id,
            item.source_b_type,
            item.source_b_record_id,
        )
        for item in records
    }


def _build_candidate(
    conflict_type,
    source_a_type,
    source_a,
    source_a_text,
    source_b_type,
    source_b,
    source_b_text,
    explanation,
    document_names,
):
    confidence_values = [
        value
        for value in (
            source_a.extraction_confidence,
            source_b.extraction_confidence,
        )
        if value is not None
    ]

    confidence = (
        min(confidence_values)
        if len(confidence_values) == 2
        else None
    )

    return {
        "conflict_type": conflict_type,
        "source_a_type": source_a_type,
        "source_a_record_id": source_a.id,
        "source_a_text": source_a_text,
        "source_a_document_id": source_a.source_document_id,
        "source_a_document_name": document_names.get(
            source_a.source_document_id
        ),
        "source_a_page_number": source_a.page_number,
        "source_a_snippet": source_a.source_snippet,
        "source_b_type": source_b_type,
        "source_b_record_id": source_b.id,
        "source_b_text": source_b_text,
        "source_b_document_id": source_b.source_document_id,
        "source_b_document_name": document_names.get(
            source_b.source_document_id
        ),
        "source_b_page_number": source_b.page_number,
        "source_b_snippet": source_b.source_snippet,
        "explanation": explanation,
        "confidence": confidence,
        "severity": "medium",
        "review_status": "needs_review",
    }


def detect_and_persist_contradictions(db, case_id, analysis_run_id):
    """
    Detect conservative date and numeric discrepancy candidates
    for one completed case-understanding run.

    Original evidence is never modified. Existing contradiction
    records are preserved, and duplicate candidates are skipped.
    """
    document_names = _source_document_names(db, case_id)
    existing = _existing_keys(db, case_id, analysis_run_id)

    events = (
        db.query(CaseEvent)
        .filter(
            CaseEvent.case_id == case_id,
            CaseEvent.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(CaseEvent.id.asc())
        .all()
    )

    facts = (
        db.query(CaseFact)
        .filter(
            CaseFact.case_id == case_id,
            CaseFact.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(CaseFact.id.asc())
        .all()
    )

    candidates = []

    # Date discrepancies: only identical, sufficiently descriptive
    # event descriptions with different explicit dates.
    for first, second in combinations(events, 2):
        if not first.event_date or not second.event_date:
            continue

        # Two dates extracted from the same source statement in the
        # same document are not independent evidence of a contradiction.
        same_source_document = (
            first.source_document_id is not None
            and first.source_document_id == second.source_document_id
        )
        first_snippet = (
            _normalize_text(first.source_snippet)
            if isinstance(first.source_snippet, str)
            else ""
        )
        second_snippet = (
            _normalize_text(second.source_snippet)
            if isinstance(second.source_snippet, str)
            else ""
        )

        if (
            same_source_document
            and first_snippet
            and first_snippet == second_snippet
        ):
            continue

        first_description = _normalize_text(first.event_description)
        second_description = _normalize_text(second.event_description)

        if len(first_description) < 12:
            continue

        if first_description != second_description:
            continue

        if first.event_date == second.event_date:
            continue

        key = (
            "date_discrepancy",
            "event",
            first.id,
            "event",
            second.id,
        )
        if key in existing:
            continue

        candidates.append(
            _build_candidate(
                "date_discrepancy",
                "event",
                first,
                f"{first.event_description} (date: {first.event_date.isoformat()})",
                "event",
                second,
                f"{second.event_description} (date: {second.event_date.isoformat()})",
                (
                    "The event descriptions match, but the recorded dates "
                    "differ. A lawyer should inspect both original sources "
                    "before deciding whether this is a true contradiction."
                ),
                document_names,
            )
        )
        existing.add(key)

    # Numeric discrepancies: the normalized fact wording must match
    # exactly after replacing numeric values, and the values must differ.
    for first, second in combinations(facts, 2):
        if first.fact_type != second.fact_type:
            continue

        first_signature = _numeric_signature(first.fact_text)
        second_signature = _numeric_signature(second.fact_text)

        if not first_signature or not second_signature:
            continue

        first_template, first_values = first_signature
        second_template, second_values = second_signature

        if first_template != second_template:
            continue

        if first_values == second_values:
            continue

        key = (
            "numeric_discrepancy",
            "fact",
            first.id,
            "fact",
            second.id,
        )
        if key in existing:
            continue

        candidates.append(
            _build_candidate(
                "numeric_discrepancy",
                "fact",
                first,
                first.fact_text,
                "fact",
                second,
                second.fact_text,
                (
                    "The fact descriptions have the same wording and "
                    "fact type, but contain different numeric values. "
                    "Verify the units and original evidence."
                ),
                document_names,
            )
        )
        existing.add(key)

    saved = []

    for candidate in candidates:
        record = CaseContradiction(
            case_id=case_id,
            ai_analysis_run_id=analysis_run_id,
            **candidate,
        )
        db.add(record)
        saved.append(record)

    if saved:
        db.flush()

    return saved
