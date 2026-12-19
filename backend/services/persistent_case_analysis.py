import copy
import hashlib
import json
import logging
from typing import Any

from sqlalchemy.orm import Session

from models.ai_analysis_chunk import AIAnalysisChunk
from services import case_analysis


logger = logging.getLogger(__name__)

PROMPT_VERSION = "case-analysis-v1"
MAX_TOTAL_INPUT_CHARS = 300000


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _validate_chunk_result(result: dict[str, Any]) -> dict[str, Any]:
    try:
        return case_analysis._validate_result(result)
    except case_analysis.CaseAnalysisError as exc:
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

        result["parties"] = valid_parties
        return case_analysis._validate_result(result)


def _canonicalize_chunk_sources(
    result: dict[str, Any],
    document_filename: str,
) -> dict[str, Any]:
    """Assign the actual uploaded filename to entities extracted from this document."""
    normalized = copy.deepcopy(result)

    for key in ("parties", "facts", "events", "claims"):
        for item in normalized.get(key, []):
            if isinstance(item, dict):
                item["source_document"] = document_filename

    return normalized


def _merge_chunk_results(
    chunk_results: list[dict[str, Any]],
) -> dict[str, Any]:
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
                if key == "events":
                    description = item.get("event_description")
                    event_date = item.get("event_date")
                    source_document = item.get("source_document")
                    page_number = item.get("page_number")

                    if (
                        isinstance(description, str)
                        and description.strip()
                        and event_date
                        and source_document
                        and page_number is not None
                    ):
                        normalized_description = " ".join(
                            description.casefold().split()
                        )
                        fingerprint = (
                            str(event_date),
                            source_document.strip().casefold(),
                            page_number,
                            normalized_description,
                        )
                    else:
                        fingerprint = json.dumps(
                            item,
                            sort_keys=True,
                            ensure_ascii=False,
                            default=str,
                        )
                else:
                    fingerprint = json.dumps(
                        item,
                        sort_keys=True,
                        ensure_ascii=False,
                        default=str,
                    )

                if fingerprint not in seen:
                    seen.add(fingerprint)
                    merged[key].append(item)

    return case_analysis._validate_result(merged)


def analyze_documents_with_cache(
    documents: list[Any],
    db: Session,
    analysis_run_id: int,
) -> dict[str, Any]:
    total_chars = sum(
        len(document.extracted_text or "")
        for document in documents
    )

    if total_chars > MAX_TOTAL_INPUT_CHARS:
        raise case_analysis.CaseAnalysisError(
            "Combined document text exceeds the supported 300,000 character limit."
        )

    all_results: list[dict[str, Any]] = []

    for document in documents:
        document_text = (document.extracted_text or "").strip()

        if not document_text:
            continue

        document_hash = _sha256(document_text)
        chunks = case_analysis._split_case_text_into_chunks(document_text)

        logger.info(
            "Processing document %s in %s chunks",
            document.filename,
            len(chunks),
        )

        for index, chunk in enumerate(chunks):
            chunk_index = index + 1
            prompt_text = (
                f"--- DOCUMENT: {document.filename} ---\n"
                f"{chunk}"
            )
            chunk_hash = _sha256(prompt_text)

            cached = (
                db.query(AIAnalysisChunk)
                .filter(
                    AIAnalysisChunk.document_id == document.id,
                    AIAnalysisChunk.document_hash == document_hash,
                    AIAnalysisChunk.chunk_index == chunk_index,
                    AIAnalysisChunk.model_name == case_analysis.GROQ_MODEL,
                    AIAnalysisChunk.prompt_version == PROMPT_VERSION,
                )
                .first()
            )

            if (
                cached is not None
                and cached.status == "completed"
                and cached.result_json
                and cached.chunk_hash == chunk_hash
            ):
                try:
                    result = _validate_chunk_result(
                        json.loads(cached.result_json)
                    )
                    result = _canonicalize_chunk_sources(
                        result,
                        document.filename,
                    )
                    cached.analysis_run_id = analysis_run_id
                    db.commit()
                    all_results.append(result)
                    logger.info(
                        "Reused cached document %s chunk %s/%s",
                        document.id,
                        chunk_index,
                        len(chunks),
                    )
                    continue
                except (ValueError, TypeError, case_analysis.CaseAnalysisError):
                    logger.warning(
                        "Cached result invalid for document %s chunk %s; reprocessing",
                        document.id,
                        chunk_index,
                    )

            if cached is None:
                cached = AIAnalysisChunk(
                    document_id=document.id,
                    document_hash=document_hash,
                    chunk_hash=chunk_hash,
                    chunk_index=chunk_index,
                    model_name=case_analysis.GROQ_MODEL,
                    prompt_version=PROMPT_VERSION,
                    status="pending",
                    analysis_run_id=analysis_run_id,
                )
                db.add(cached)
            else:
                cached.chunk_hash = chunk_hash
                cached.status = "pending"
                cached.result_json = None
                cached.error_message = None
                cached.analysis_run_id = analysis_run_id

            db.commit()
            db.refresh(cached)

            try:
                prompt = case_analysis._build_prompt(prompt_text)
                response_text = case_analysis._call_groq(prompt)
                raw_result = case_analysis._extract_json(response_text)
                result = _validate_chunk_result(raw_result)
                result = _canonicalize_chunk_sources(
                    result,
                    document.filename,
                )

                cached.result_json = json.dumps(
                    result,
                    ensure_ascii=False,
                    default=str,
                )
                cached.status = "completed"
                cached.error_message = None
                cached.analysis_run_id = analysis_run_id
                db.commit()

                all_results.append(result)

                logger.info(
                    "Saved document %s chunk %s/%s",
                    document.id,
                    chunk_index,
                    len(chunks),
                )

            except Exception as exc:
                db.rollback()

                failed = (
                    db.query(AIAnalysisChunk)
                    .filter(
                        AIAnalysisChunk.document_id == document.id,
                        AIAnalysisChunk.document_hash == document_hash,
                        AIAnalysisChunk.chunk_index == chunk_index,
                        AIAnalysisChunk.model_name == case_analysis.GROQ_MODEL,
                        AIAnalysisChunk.prompt_version == PROMPT_VERSION,
                    )
                    .first()
                )

                if failed is not None:
                    failed.status = "failed"
                    failed.error_message = str(exc)[:4000]
                    failed.analysis_run_id = analysis_run_id
                    db.commit()

                raise

    if not all_results:
        raise case_analysis.CaseAnalysisError(
            "No document text was available for AI analysis."
        )

    return _merge_chunk_results(all_results)
