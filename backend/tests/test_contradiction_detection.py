from datetime import date

from tests.conftest import TestSessionLocal
from tests.test_latest_case_analysis_api import (
    _register_and_create_case,
    _save_analysis,
)
from models.case_contradiction import CaseContradiction
from models.case_event import CaseEvent
from models.case_fact import CaseFact
from models.document import Document
from services.contradiction_detection import (
    detect_and_persist_contradictions,
)


def test_detects_date_and_numeric_discrepancies_with_provenance():
    token, case_id = _register_and_create_case()
    db = TestSessionLocal()

    try:
        run_id = _save_analysis(
            db,
            case_id,
            "Contradiction detection test",
            include_records=True,
        )

        document = (
            db.query(Document)
            .filter(Document.case_id == case_id)
            .first()
        )

        db.add_all([
            CaseEvent(
                case_id=case_id,
                event_date=date(2024, 1, 10),
                event_description="The company submitted its tax return",
                source_document_id=document.id,
                source_snippet="Tax return submission record",
                page_number=10,
                extraction_confidence=0.95,
                ai_analysis_run_id=run_id,
            ),
            CaseEvent(
                case_id=case_id,
                event_date=date(2024, 1, 15),
                event_description="The company submitted its tax return",
                source_document_id=document.id,
                source_snippet="Alternative submission date in notice",
                page_number=12,
                extraction_confidence=0.88,
                ai_analysis_run_id=run_id,
            ),
            CaseFact(
                case_id=case_id,
                fact_text="Total bank credits were PKR 172,000,000",
                fact_type="financial",
                source_document_id=document.id,
                source_snippet="Bank statement total",
                page_number=20,
                extraction_confidence=0.94,
                ai_analysis_run_id=run_id,
            ),
            CaseFact(
                case_id=case_id,
                fact_text="Total bank credits were PKR 160,000,000",
                fact_type="financial",
                source_document_id=document.id,
                source_snippet="Assessment order total",
                page_number=25,
                extraction_confidence=0.86,
                ai_analysis_run_id=run_id,
            ),
        ])
        db.commit()

        detected = detect_and_persist_contradictions(
            db, case_id, run_id
        )

        assert len(detected) == 2

        by_type = {item.conflict_type: item for item in detected}

        date_item = by_type["date_discrepancy"]
        assert date_item.review_status == "needs_review"
        assert date_item.source_a_document_name == "evidence.pdf"
        assert date_item.source_b_document_name == "evidence.pdf"
        assert date_item.source_a_page_number == 10
        assert date_item.source_b_page_number == 12
        assert date_item.source_a_snippet
        assert date_item.source_b_snippet

        numeric_item = by_type["numeric_discrepancy"]
        assert numeric_item.review_status == "needs_review"
        assert "172,000,000" in numeric_item.source_a_text
        assert "160,000,000" in numeric_item.source_b_text
        assert numeric_item.source_a_page_number == 20
        assert numeric_item.source_b_page_number == 25

        db.commit()

        repeated = detect_and_persist_contradictions(
            db, case_id, run_id
        )
        assert repeated == []

        total = (
            db.query(CaseContradiction)
            .filter(
                CaseContradiction.case_id == case_id,
                CaseContradiction.ai_analysis_run_id == run_id,
            )
            .count()
        )
        assert total == 2

    finally:
        db.close()


def test_does_not_flag_unrelated_events_or_facts():
    token, case_id = _register_and_create_case()
    db = TestSessionLocal()

    try:
        run_id = _save_analysis(
            db,
            case_id,
            "False positive test",
            include_records=True,
        )

        document = (
            db.query(Document)
            .filter(Document.case_id == case_id)
            .first()
        )

        db.add_all([
            CaseEvent(
                case_id=case_id,
                event_date=date(2024, 1, 10),
                event_description="The company signed the loan agreement",
                source_document_id=document.id,
                page_number=3,
                ai_analysis_run_id=run_id,
            ),
            CaseEvent(
                case_id=case_id,
                event_date=date(2024, 2, 10),
                event_description="The company received a tax notice",
                source_document_id=document.id,
                page_number=8,
                ai_analysis_run_id=run_id,
            ),
            CaseFact(
                case_id=case_id,
                fact_text="Loan amount was PKR 24,000,000",
                fact_type="financial",
                source_document_id=document.id,
                page_number=4,
                ai_analysis_run_id=run_id,
            ),
            CaseFact(
                case_id=case_id,
                fact_text="Tax demand was PKR 48,000,000",
                fact_type="financial",
                source_document_id=document.id,
                page_number=9,
                ai_analysis_run_id=run_id,
            ),
        ])
        db.commit()

        detected = detect_and_persist_contradictions(
            db, case_id, run_id
        )

        assert detected == []

    finally:
        db.close()


def test_same_source_statement_is_not_a_date_contradiction():
    token, case_id = _register_and_create_case()
    db = TestSessionLocal()

    try:
        run_id = _save_analysis(
            db,
            case_id,
            "Same source statement regression test",
            include_records=True,
        )

        document = (
            db.query(Document)
            .filter(Document.case_id == case_id)
            .first()
        )

        same_snippet = (
            "The petitioner obtained confirmations during "
            "December 2024 and January 2025"
        )

        db.add_all([
            CaseEvent(
                case_id=case_id,
                event_date=date(2024, 12, 1),
                event_description=(
                    "Petitioner obtained additional customer and "
                    "supplier confirmations"
                ),
                source_document_id=document.id,
                source_snippet=same_snippet,
                page_number=None,
                extraction_confidence=0.99,
                ai_analysis_run_id=run_id,
            ),
            CaseEvent(
                case_id=case_id,
                event_date=date(2025, 1, 1),
                event_description=(
                    "Petitioner obtained additional customer and "
                    "supplier confirmations"
                ),
                source_document_id=document.id,
                source_snippet=same_snippet,
                page_number=None,
                extraction_confidence=0.99,
                ai_analysis_run_id=run_id,
            ),
        ])
        db.commit()

        detected = detect_and_persist_contradictions(
            db, case_id, run_id
        )

        assert detected == []

        saved_count = (
            db.query(CaseContradiction)
            .filter(
                CaseContradiction.case_id == case_id,
                CaseContradiction.ai_analysis_run_id == run_id,
            )
            .count()
        )
        assert saved_count == 0

    finally:
        db.close()
