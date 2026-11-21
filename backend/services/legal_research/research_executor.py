
import json
import re
from datetime import datetime, timezone

from database import SessionLocal as DefaultSessionLocal

BACKGROUND_SESSION_FACTORY = DefaultSessionLocal

from models.legal_issue import LegalIssue
from models.legal_authority import LegalAuthority
from models.research_query import ResearchQuery
from models.research_run import ResearchRun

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
