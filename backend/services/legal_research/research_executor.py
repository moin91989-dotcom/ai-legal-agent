
import json
import re
from datetime import datetime, timezone

from database import SessionLocal as DefaultSessionLocal

BACKGROUND_SESSION_FACTORY = DefaultSessionLocal

from models.legal_issue import LegalIssue
from models.legal_authority import LegalAuthority
from models.research_query import ResearchQuery
from models.research_run import ResearchRun
from models.judgment import Judgment
from models.judgment_analysis import JudgmentAnalysis

from services.legal_research.query_builder import (
    build_legal_search_queries,
)
from services.legal_research.pakistan_code import (
    search_pakistan_code,
    fetch_legislation_pdf_url,
)
from services.legal_research.provision_extractor import (
    download_legal_pdf,
    extract_article_from_pdf,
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

        run.status = "running"
        run.progress = 5
        run.current_stage = "loading_legal_issues"
        run.started_at = datetime.now(timezone.utc)
        db.commit()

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
                "issue_question": issue.issue_question,
                "title": issue.title,
                "description": issue.description or "",
            }
            for issue in issues
        ]

        run.current_stage = "building_search_queries"
        run.progress = 10
        db.commit()

        queries = build_legal_search_queries(issue_inputs)

        if not queries:
            raise ValueError(
                "No legislation search queries were generated."
            )

        saved_authorities = 0
        retrieval_warnings = []
        total_queries = len(queries)

        for query_index, query_data in enumerate(queries):
            issue_index = query_data["issue_index"]

            if issue_index < 0 or issue_index >= len(issues):
                retrieval_warnings.append(
                    f"Invalid issue index {issue_index} "
                    f"for query '{query_data.get('query_text', '')}'."
                )
                continue

            issue = issues[issue_index]

            run.current_stage = "searching_pakistan_code"
            run.progress = min(
                90,
                15 + int((query_index / total_queries) * 70),
            )
            db.commit()

            try:
                results = search_pakistan_code(
                    query_data["query_text"],
                    search_type="phrase",
                    max_results=10,
                )

            except Exception as exc:
                retrieval_warnings.append(
                    f"Pakistan Code search failed for query "
                    f"'{query_data['query_text']}': {str(exc)[:300]}"
                )
                results = []

            research_query = ResearchQuery(
                research_run_id=run.id,
                legal_issue_id=issue.id,
                query_text=query_data["query_text"],
                query_type=query_data["query_type"],
                provider="pakistan_code",
                results_count=len(results),
            )

            db.add(research_query)
            db.commit()

            for result in results:
                article_numbers = _extract_article_numbers(
                    result.get("description", "")
                )

                if not article_numbers:
                    continue

                try:
                    pdf_url = fetch_legislation_pdf_url(
                        result["source_url"]
                    )

                    pdf_content = download_legal_pdf(pdf_url)

                except Exception as exc:
                    retrieval_warnings.append(
                        f"PDF retrieval failed for "
                        f"'{result.get('title', 'Unknown law')}': "
                        f"{str(exc)[:300]}"
                    )
                    continue

                for article_number in article_numbers:
                    try:
                        provision = extract_article_from_pdf(
                            pdf_content,
                            article_number,
                        )

                    except Exception as exc:
                        retrieval_warnings.append(
                            f"Article {article_number} extraction failed "
                            f"from '{result.get('title', 'Unknown law')}': "
                            f"{str(exc)[:300]}"
                        )
                        continue

                    existing = (
                        db.query(LegalAuthority)
                        .filter(
                            LegalAuthority.case_id == run.case_id,
                            LegalAuthority.legal_issue_id == issue.id,
                            LegalAuthority.source_url == result["source_url"],
                            LegalAuthority.provision_type == "article",
                            LegalAuthority.provision_number == article_number,
                        )
                        .first()
                    )

                    if existing:
                        continue

                    authority = LegalAuthority(
                        case_id=run.case_id,
                        legal_issue_id=issue.id,
                        law_name=result["title"],
                        provision_type="article",
                        provision_number=article_number,
                        provision_title=None,
                        provision_text=provision["provision_text"],
                        jurisdiction="Pakistan",
                        source_url=result["source_url"],
                        source_name=result["source_name"],
                        verification_status="unverified",
                    )

                    db.add(authority)
                    db.commit()
                    saved_authorities += 1

        # Separate, failure-tolerant judgment research stage.
        judgment_query_count = 0
        local_judgment_results = 0
        external_judgment_results = 0
        saved_judgment_analyses = 0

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

                except Exception as exc:
                    db.rollback()
                    retrieval_warnings.append(
                        f"Judgment analysis failed for judgment "
                        f"{judgment_id}: {str(exc)[:300]}"
                    )

            try:
                external_results = search_external_judgments(
                    query_text, limit=10
                )
                if not isinstance(external_results, list):
                    external_results = []
            except Exception as exc:
                external_results = []
                retrieval_warnings.append(
                    f"External case-law search failed: {str(exc)[:300]}"
                )

            external_judgment_results += len(external_results)

            # Persist query metadata and counts only, never external case content.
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
        config["saved_judgment_analyses"] = saved_judgment_analyses
        config["generated_queries"] = len(queries)
        config["retrieval_warnings"] = retrieval_warnings
        config["retrieval_warning_count"] = len(retrieval_warnings)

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
