
import json
import re
from urllib.parse import urlparse
from datetime import datetime, timezone

from database import SessionLocal as DefaultSessionLocal

BACKGROUND_SESSION_FACTORY = DefaultSessionLocal

from models.case import Case
from models.case_claim import CaseClaim
from models.legal_issue import LegalIssue
from models.legal_authority import LegalAuthority
from models.research_query import ResearchQuery
from models.research_source import ResearchSource
from models.research_run import ResearchRun
from models.judgment import Judgment
from models.judgment_analysis import JudgmentAnalysis

from services.legal_research.pakistan_code import (
    search_pakistan_code,
    fetch_legislation_pdf_url,
)
from services.legal_research.provision_extractor import (
    download_legal_pdf,
    extract_provision_from_pdf,
    extract_pdf_pages,
)
from services.legal_research.legislation_references import (
    build_legislation_references,
    verify_legislation_document,
)
from services.legal_research.judgment_query_builder import (
    build_judgment_search_queries,
)
from services.legal_research.judgment_retrieval import (
    search_local_judgments,
    search_external_judgments,
)
from services.legal_research.judgment_analysis import (
    analyze_judgment,
)


from services.legal_research.precedent_persistence import (
    classify_and_persist_precedent,
)



def _refresh_existing_authority_if_unverified(
    db,
    authority,
    provision_text,
    provision_title,
):
    """Refresh stale official extraction without overwriting lawyer review."""
    if authority.verification_status != "unverified":
        return False

    authority.provision_text = provision_text
    authority.provision_title = provision_title
    db.add(authority)
    db.commit()
    return True


def _persist_precedent_safely(
    db,
    case_id,
    issue,
    judgment,
    case_context,
    analysis,
    retrieval_warnings,
):
    try:
        result = classify_and_persist_precedent(
            db=db,
            case_id=case_id,
            legal_issue_id=issue.id,
            judgment_id=judgment.id,
            case_context=case_context,
            issue_context={
                "title": issue.title or "",
                "issue_question": issue.issue_question or "",
                "description": issue.description or "",
                "category": issue.category or "",
                "priority": issue.priority or "",
                "confidence": issue.confidence,
            },
            judgment_metadata={
                "title": judgment.title or "",
                "citation": judgment.citation or "",
                "court": judgment.court or "",
                "case_number": judgment.case_number or "",
                "bench": judgment.bench or "",
                "judges": judgment.judges or "",
                "decision_date": (
                    judgment.decision_date.isoformat()
                    if judgment.decision_date
                    else None
                ),
                "source_url": judgment.source_url or "",
                "source_name": judgment.source_name or "",
                "verification_status": judgment.verification_status or "unverified",
            },
            judgment_analysis=analysis,
        )
        return bool(result.get("created"))

    except Exception as exc:
        db.rollback()
        retrieval_warnings.append(
            f"Precedent classification failed for judgment "
            f"{judgment.id}, issue {issue.id}: {str(exc)[:300]}"
        )
        return False


def _extract_article_numbers(description: str) -> list[str]:
    """Extract only explicitly mentioned Article references."""

    if not isinstance(description, str):
        return []

    references = []

    pattern = (
        r"\bArticles?\s+"
        r"(\d{1,3}[A-Z]?"
        r"(?:\s*(?:,|and|&)\s*\d{1,3}[A-Z]?)*)"
    )

    for match in re.finditer(pattern, description, re.IGNORECASE):
        numbers = re.findall(
            r"\d{1,3}[A-Z]?",
            match.group(1),
            re.IGNORECASE,
        )

        references.extend(numbers)

    return list(dict.fromkeys(references))


def execute_legal_research(research_run_id: int) -> None:
    """Execute legislation research in an independent DB session."""

    db = BACKGROUND_SESSION_FACTORY()

    try:
        run = (
            db.query(ResearchRun)
            .filter(ResearchRun.id == research_run_id)
            .first()
        )

        if run is None:
            return

        research_config = {}
        if run.research_config:
            try:
                parsed_config = json.loads(run.research_config)
                if isinstance(parsed_config, dict):
                    research_config = parsed_config
            except (TypeError, ValueError):
                research_config = {}

        judge_name = research_config.get("judge_name")
        if isinstance(judge_name, str):
            judge_name = judge_name.strip()[:150] or None
        else:
            judge_name = None

        run.status = "running"
        run.progress = 5
        run.current_stage = "loading_legal_issues"
        run.started_at = datetime.now(timezone.utc)
        db.commit()

        case = (
            db.query(Case)
            .filter(Case.id == run.case_id)
            .first()
        )

        if case is None:
            raise ValueError("Research case was not found.")

        issues = (
            db.query(LegalIssue)
            .filter(LegalIssue.case_id == run.case_id)
            .order_by(LegalIssue.id.asc())
            .limit(20)
            .all()
        )

        if not issues:
            raise ValueError(
                "No legal issues found. Analyze the case first."
            )

        issue_inputs = [
            {
                "id": issue.id,
                "issue_question": issue.issue_question,
                "title": issue.title,
                "description": issue.description or "",
            }
            for issue in issues
        ]

        case_claims = (
            db.query(CaseClaim)
            .filter(CaseClaim.case_id == run.case_id)
            .order_by(CaseClaim.id.asc())
            .limit(20)
            .all()
        )

        precedent_case_context = {
            "case_name": case.case_name or "",
            "case_number": case.case_number or "",
            "case_type": case.case_type or "",
            "description": (case.description or "")[:4000],
            "claims": [
                {
                    "claim_type": claim.claim_type or "unspecified",
                    "claim_text": (claim.claim_text or "")[:600],
                    "raised_by_party_id": claim.raised_by_party_id,
                    "source_snippet": (claim.source_snippet or "")[:300],
                    "extraction_confidence": claim.extraction_confidence,
                }
                for claim in case_claims
            ],
        }

        run.current_stage = "identifying_legislation_references"
        run.progress = 10
        db.commit()

        legislation_groups = build_legislation_references(
            case.description or "",
            issue_inputs,
        )

        saved_authorities = 0
        retrieval_warnings = []

        if not legislation_groups:
            retrieval_warnings.append(
                "No explicitly named legislation and provision references "
                "were found for Pakistan Code retrieval."
            )

        total_queries = max(len(legislation_groups), 1)

        for query_index, group in enumerate(legislation_groups):
            law_name = group["law_name"]
            query_text = group["search_query"]

            run.current_stage = "searching_pakistan_code"
            run.progress = min(
                85,
                15 + int((query_index / total_queries) * 65),
            )
            db.commit()

            try:
                results = search_pakistan_code(
                    query_text,
                    search_type="and",
                    max_results=10,
                )
                if not isinstance(results, list):
                    retrieval_warnings.append(
                        f"Pakistan Code returned an invalid result list "
                        f"for '{law_name}'."
                    )
                    results = []

            except Exception as exc:
                retrieval_warnings.append(
                    f"Pakistan Code search failed for '{law_name}': "
                    f"{str(exc)[:300]}"
                )
                results = []

            research_query = ResearchQuery(
                research_run_id=run.id,
                legal_issue_id=None,
                query_text=query_text,
                query_type="legislation",
                provider="pakistan_code",
                results_count=len(results),
            )
            db.add(research_query)
            db.commit()

            seen_pdf_urls = set()

            for result in results:
                if not isinstance(result, dict):
                    continue

                detail_url = result.get("source_url")
                if not isinstance(detail_url, str) or not detail_url.strip():
                    retrieval_warnings.append(
                        f"Pakistan Code returned a result without a valid "
                        f"source URL for '{law_name}'."
                    )
                    continue

                try:
                    pdf_url = fetch_legislation_pdf_url(detail_url)

                    if not isinstance(pdf_url, str) or not pdf_url.strip():
                        raise ValueError("No official PDF URL was resolved.")

                    if pdf_url in seen_pdf_urls:
                        continue

                    seen_pdf_urls.add(pdf_url)
                    pdf_content = download_legal_pdf(pdf_url)
                    pages = extract_pdf_pages(pdf_content)

                    if not pages or not isinstance(pages[0], dict):
                        raise ValueError("PDF has no readable first page.")

                    first_page_text = pages[0].get("text", "")

                    if not verify_legislation_document(
                        first_page_text,
                        law_name,
                    ):
                        retrieval_warnings.append(
                            f"Downloaded PDF did not match expected law "
                            f"'{law_name}': {pdf_url}"
                        )
                        continue

                except Exception as exc:
                    retrieval_warnings.append(
                        f"PDF retrieval or identity verification failed "
                        f"for '{law_name}': {str(exc)[:300]}"
                    )
                    continue

                for reference in group["references"]:
                    issue_id = reference["legal_issue_id"]

                    if issue_id is None:
                        issue = None
                    else:
                        issue = next(
                            (item for item in issues if item.id == issue_id),
                            None,
                        )

                        if issue is None:
                            retrieval_warnings.append(
                                f"Skipped a provision reference with unknown "
                                f"legal issue ID {issue_id}."
                            )
                            continue

                    provision_type = reference["provision_type"]
                    base_number = reference["provision_number"]
                    subsection = reference.get("subsection")

                    stored_number = (
                        f"{base_number}({subsection})"
                        if subsection
                        else base_number
                    )

                    try:
                        provision = extract_provision_from_pdf(
                            pdf_content,
                            provision_type,
                            base_number,
                            subsection=subsection,
                        )
                    except Exception as exc:
                        retrieval_warnings.append(
                            f"{provision_type.title()} {stored_number} "
                            f"extraction failed from '{law_name}': "
                            f"{str(exc)[:300]}"
                        )
                        continue

                    provision_title = (
                        f"{provision_type.title()} {base_number} "
                        f"(subsection {subsection})"
                        if subsection
                        else None
                    )

                    existing = (
                        db.query(LegalAuthority)
                        .filter(
                            LegalAuthority.case_id == run.case_id,
                            LegalAuthority.legal_issue_id == issue_id,
                            LegalAuthority.source_url == pdf_url,
                            LegalAuthority.provision_type == provision_type,
                            LegalAuthority.provision_number == stored_number,
                        )
                        .first()
                    )

                    if existing:
                        _refresh_existing_authority_if_unverified(
                            db=db,
                            authority=existing,
                            provision_text=provision["provision_text"],
                            provision_title=provision_title,
                        )
                        continue

                    authority = LegalAuthority(
                        case_id=run.case_id,
                        legal_issue_id=issue_id,
                        law_name=law_name,
                        provision_type=provision_type,
                        provision_number=stored_number,
                        provision_title=provision_title,
                        provision_text=provision["provision_text"],
                        jurisdiction="Pakistan",
                        source_url=pdf_url,
                        source_name="Pakistan Code",
                        verification_status="unverified",
                    )

                    db.add(authority)
                    db.commit()
                    saved_authorities += 1

        # Separate, failure-tolerant judgment research stage.
        judgment_query_count = 0
        local_judgment_results = 0
        external_judgment_results = 0
        attempted_external_case_ids = set()
        external_judgment_ids = {}
        external_judgment_analyses = 0
        external_judgment_analysis_attempts = 0
        external_full_text_retrieval_attempts = 0
        external_full_text_retrieved = 0
        external_full_text_retrieval_failures = 0
        saved_judgment_analyses = 0
        saved_precedents = 0

        run.current_stage = "building_judgment_queries"
        run.progress = 92
        db.commit()

        try:
            judgment_queries = build_judgment_search_queries(issue_inputs)
        except Exception as exc:
            judgment_queries = []
            retrieval_warnings.append(
                f"Judgment query generation failed: {str(exc)[:300]}"
            )

        for judgment_query in judgment_queries:
            issue_index = judgment_query.get("issue_index")

            if (
                not isinstance(issue_index, int)
                or isinstance(issue_index, bool)
                or issue_index < 0
                or issue_index >= len(issues)
            ):
                retrieval_warnings.append(
                    "Skipped judgment query with invalid issue index."
                )
                continue

            issue = issues[issue_index]
            query_text = judgment_query["query_text"]
            judgment_query_count += 1

            run.current_stage = "searching_judgments"
            db.commit()

            try:
                local_results = search_local_judgments(
                    db, query_text, limit=20
                )
                if not isinstance(local_results, list):
                    local_results = []
            except Exception as exc:
                local_results = []
                retrieval_warnings.append(
                    f"Local judgment search failed: {str(exc)[:300]}"
                )

            local_judgment_results += len(local_results)

            db.add(ResearchQuery(
                research_run_id=run.id,
                legal_issue_id=issue.id,
                query_text=query_text,
                query_type="judgment",
                provider="local_judgments",
                results_count=len(local_results),
            ))
            db.commit()

            for result in local_results:
                judgment_id = result.get("judgment_id")

                if (
                    not isinstance(judgment_id, int)
                    or isinstance(judgment_id, bool)
                    or not result.get("has_full_text")
                ):
                    continue

                judgment = (
                    db.query(Judgment)
                    .filter(Judgment.id == judgment_id)
                    .first()
                )

                if (
                    judgment is None
                    or not isinstance(judgment.judgment_text, str)
                    or len(judgment.judgment_text.strip()) < 200
                ):
                    continue

                existing_analysis = (
                    db.query(JudgmentAnalysis)
                    .filter(
                        JudgmentAnalysis.judgment_id == judgment.id,
                        JudgmentAnalysis.research_run_id == run.id,
                        JudgmentAnalysis.legal_issue_id == issue.id,
                    )
                    .first()
                )

                if existing_analysis:
                    if existing_analysis.analysis_status == "completed":
                        existing_analysis_data = {
                            "summary": existing_analysis.summary or "",
                            "legal_issues": existing_analysis.legal_issues or "",
                            "parties_arguments": existing_analysis.parties_arguments or "",
                            "court_reasoning": existing_analysis.court_reasoning or "",
                            "holding": existing_analysis.holding or "",
                            "legal_principles": existing_analysis.legal_principles or "",
                            "relevant_paragraphs": existing_analysis.relevant_paragraphs or "",
                        }

                        if _persist_precedent_safely(
                            db=db,
                            case_id=run.case_id,
                            issue=issue,
                            judgment=judgment,
                            case_context=precedent_case_context,
                            analysis=existing_analysis_data,
                            retrieval_warnings=retrieval_warnings,
                        ):
                            saved_precedents += 1

                    continue

                try:
                    analysis = analyze_judgment(
                        judgment_text=judgment.judgment_text,
                        court=judgment.court or "",
                        title=judgment.title or "",
                        citation=judgment.citation or "",
                    )

                    db.add(JudgmentAnalysis(
                        judgment_id=judgment.id,
                        research_run_id=run.id,
                        legal_issue_id=issue.id,
                        summary=analysis.get("summary"),
                        legal_issues=analysis.get("legal_issues"),
                        parties_arguments=analysis.get("parties_arguments"),
                        court_reasoning=analysis.get("court_reasoning"),
                        holding=analysis.get("holding"),
                        legal_principles=analysis.get("legal_principles"),
                        relevant_paragraphs=analysis.get("relevant_paragraphs"),
                        analysis_status="completed",
                    ))
                    db.commit()
                    saved_judgment_analyses += 1

                    if _persist_precedent_safely(
                        db=db,
                        case_id=run.case_id,
                        issue=issue,
                        judgment=judgment,
                        case_context=precedent_case_context,
                        analysis=analysis,
                        retrieval_warnings=retrieval_warnings,
                    ):
                        saved_precedents += 1

                except Exception as exc:
                    db.rollback()
                    retrieval_warnings.append(
                        f"Judgment analysis failed for judgment "
                        f"{judgment_id}: {str(exc)[:300]}"
                    )

            try:
                search_kwargs = {"limit": 10}
                if judge_name:
                    search_kwargs["judge"] = judge_name

                external_results = search_external_judgments(
                    query_text,
                    **search_kwargs,
                )
                if not isinstance(external_results, list):
                    external_results = []
            except Exception as exc:
                external_results = []
                retrieval_warnings.append(
                    f"External case-law search failed: {str(exc)[:300]}"
                )

            external_judgment_results += len(external_results)

            # Retrieve and analyze a controlled number of unique external judgments.
            for external_result in external_results:
                # Enforce a hard per-run cap on external judgment analyses.
                if external_judgment_analysis_attempts >= 4:
                    break
                if not isinstance(external_result, dict):
                    continue

                external_case_id = external_result.get("external_case_id")
                if (
                    not isinstance(external_case_id, int)
                    or isinstance(external_case_id, bool)
                    or external_case_id <= 0
                ):
                    continue

                judgment_id = external_judgment_ids.get(external_case_id)

                # Retrieve each external case at most once per research run.
                if judgment_id is None:
                    if external_case_id in attempted_external_case_ids:
                        continue

                    if external_full_text_retrieval_attempts >= 5:
                        continue

                    attempted_external_case_ids.add(external_case_id)
                    external_full_text_retrieval_attempts += 1

                    try:
                        from services.legal_research.external_judgment_retrieval import (
                            retrieve_and_persist_external_judgment,
                        )

                        retrieval_result = retrieve_and_persist_external_judgment(
                            db,
                            external_case_id,
                        )

                        if not retrieval_result.get("success"):
                            external_full_text_retrieval_failures += 1
                            continue

                        judgment_id = retrieval_result.get("judgment_id")
                        if (
                            not isinstance(judgment_id, int)
                            or isinstance(judgment_id, bool)
                            or judgment_id <= 0
                        ):
                            external_full_text_retrieval_failures += 1
                            retrieval_warnings.append(
                                f"External retrieval returned no valid judgment ID "
                                f"for case {external_case_id}."
                            )
                            continue

                        # Persist retrieved text before attempting AI analysis.
                        db.commit()
                        external_judgment_ids[external_case_id] = judgment_id
                        external_full_text_retrieved += 1

                    except Exception as exc:
                        db.rollback()
                        external_full_text_retrieval_failures += 1
                        retrieval_warnings.append(
                            f"External full-text retrieval failed for "
                            f"{external_case_id}: {str(exc)[:200]}"
                        )
                        continue

                judgment = (
                    db.query(Judgment)
                    .filter(Judgment.id == judgment_id)
                    .first()
                )

                if (
                    judgment is None
                    or not isinstance(judgment.judgment_text, str)
                    or len(judgment.judgment_text.strip()) < 200
                ):
                    continue

                existing_analysis = (
                    db.query(JudgmentAnalysis)
                    .filter(
                        JudgmentAnalysis.judgment_id == judgment.id,
                        JudgmentAnalysis.research_run_id == run.id,
                        JudgmentAnalysis.legal_issue_id == issue.id,
                    )
                    .first()
                )

                if existing_analysis:
                    if existing_analysis.analysis_status == "completed":
                        existing_analysis_data = {
                            "summary": existing_analysis.summary or "",
                            "legal_issues": existing_analysis.legal_issues or "",
                            "parties_arguments": existing_analysis.parties_arguments or "",
                            "court_reasoning": existing_analysis.court_reasoning or "",
                            "holding": existing_analysis.holding or "",
                            "legal_principles": existing_analysis.legal_principles or "",
                            "relevant_paragraphs": existing_analysis.relevant_paragraphs or "",
                        }

                        if _persist_precedent_safely(
                            db=db,
                            case_id=run.case_id,
                            issue=issue,
                            judgment=judgment,
                            case_context=precedent_case_context,
                            analysis=existing_analysis_data,
                            retrieval_warnings=retrieval_warnings,
                        ):
                            saved_precedents += 1

                    continue

                external_judgment_analysis_attempts += 1

                try:
                    analysis = analyze_judgment(
                        judgment_text=judgment.judgment_text,
                        court=judgment.court or "",
                        title=judgment.title or "",
                        citation=judgment.citation or "",
                    )

                    db.add(JudgmentAnalysis(
                        judgment_id=judgment.id,
                        research_run_id=run.id,
                        legal_issue_id=issue.id,
                        summary=analysis.get("summary"),
                        legal_issues=analysis.get("legal_issues"),
                        parties_arguments=analysis.get("parties_arguments"),
                        court_reasoning=analysis.get("court_reasoning"),
                        holding=analysis.get("holding"),
                        legal_principles=analysis.get("legal_principles"),
                        relevant_paragraphs=analysis.get("relevant_paragraphs"),
                        analysis_status="completed",
                    ))
                    db.commit()
                    saved_judgment_analyses += 1
                    external_judgment_analyses += 1

                    if _persist_precedent_safely(
                        db=db,
                        case_id=run.case_id,
                        issue=issue,
                        judgment=judgment,
                        case_context=precedent_case_context,
                        analysis=analysis,
                        retrieval_warnings=retrieval_warnings,
                    ):
                        saved_precedents += 1

                except Exception as exc:
                    db.rollback()
                    retrieval_warnings.append(
                        f"External judgment analysis failed for judgment "
                        f"{judgment_id}: {str(exc)[:300]}"
                    )

            # Persist external case-law references as unverified sources.
            seen_external_urls = set()

            for external_result in external_results:
                if not isinstance(external_result, dict):
                    continue

                title = external_result.get("title")
                source_url = external_result.get("source_url")

                if not isinstance(title, str) or not title.strip():
                    continue

                if not isinstance(source_url, str) or not source_url.strip():
                    continue

                source_url = source_url.strip()
                parsed_url = urlparse(source_url)

                if (
                    parsed_url.scheme.lower() not in ("http", "https")
                    or not parsed_url.hostname
                ):
                    continue

                if source_url in seen_external_urls:
                    continue

                seen_external_urls.add(source_url)

                existing_source = db.query(ResearchSource).filter(
                    ResearchSource.research_run_id == run.id,
                    ResearchSource.source_url == source_url,
                ).first()

                if existing_source:
                    continue

                metadata = {
                    "citation": external_result.get("citation"),
                    "court": external_result.get("court"),
                    "year": external_result.get("year"),
                    "provider": external_result.get("provider"),
                    "external_case_id": external_result.get("external_case_id"),
                    "snippet": (
                        external_result.get("snippet", "")[:3000]
                        if isinstance(external_result.get("snippet"), str)
                        else ""
                    ),
                }

                db.add(ResearchSource(
                    research_run_id=run.id,
                    source_name=title.strip()[:255],
                    source_type="external_judgment",
                    source_url=source_url,
                    verification_status="unverified",
                    verification_notes=json.dumps(
                        metadata,
                        ensure_ascii=False,
                    ),
                ))

            db.add(ResearchQuery(
                research_run_id=run.id,
                legal_issue_id=issue.id,
                query_text=query_text,
                query_type="judgment",
                provider="pakistan_case_law_mcp",
                results_count=len(external_results),
            ))
            db.commit()

        run.status = "completed"
        run.progress = 100
        run.current_stage = "completed"
        run.finished_at = datetime.now(timezone.utc)

        config = {}

        if run.research_config:
            try:
                config = json.loads(run.research_config)

            except (TypeError, ValueError):
                config = {}

        config["saved_authorities"] = saved_authorities
        config["judgment_queries"] = judgment_query_count
        config["local_judgment_results"] = local_judgment_results
        config["external_judgment_results"] = external_judgment_results
        config["external_full_text_retrieval_attempts"] = external_full_text_retrieval_attempts
        config["external_full_text_retrieved"] = external_full_text_retrieved
        config["external_full_text_retrieval_failures"] = external_full_text_retrieval_failures
        config["saved_judgment_analyses"] = saved_judgment_analyses
        config["saved_precedents"] = saved_precedents
        config["external_judgment_analyses"] = external_judgment_analyses
        config["generated_queries"] = len(legislation_groups)
        config["legislation_queries"] = len(legislation_groups)
        config["retrieval_warnings"] = retrieval_warnings
        config["retrieval_warning_count"] = len(retrieval_warnings)

        if retrieval_warnings:
            research_outcome = "completed_with_warnings"
        elif saved_authorities > 0:
            research_outcome = "completed_with_authorities"
        else:
            research_outcome = "no_authorities_found"

        config["research_outcome"] = research_outcome

        run.research_config = json.dumps(config)

        db.commit()

    except Exception as exc:
        db.rollback()

        run = (
            db.query(ResearchRun)
            .filter(ResearchRun.id == research_run_id)
            .first()
        )

        if run:
            run.status = "failed"
            run.current_stage = "failed"
            run.error_message = str(exc)[:2000]
            run.finished_at = datetime.now(timezone.utc)
            db.commit()

    finally:
        db.close()
