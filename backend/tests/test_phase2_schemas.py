
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from schemas.legal_issue import LegalIssueCreate, LegalIssueResponse
from schemas.legal_authority import (
    LegalAuthorityCreate,
    LegalAuthorityResponse,
)
from schemas.judgment import JudgmentCreate, JudgmentResponse
from schemas.precedent import PrecedentCreate, PrecedentResponse
from schemas.legal_research import (
    LegalResearchCreate,
    LegalResearchStatusResponse,
    ResearchSourceResponse,
    ResearchQueryResponse,
)


def test_legal_issue_create_valid_data():
    issue = LegalIssueCreate(
        title="Contract Breach",
        issue_question="Was the contract legally breached?",
        priority=3,
    )

    assert issue.title == "Contract Breach"
    assert issue.priority == 3


def test_legal_issue_rejects_short_title():
    with pytest.raises(ValidationError):
        LegalIssueCreate(
            title="AB",
            issue_question="Was the contract legally breached?",
        )


def test_legal_authority_create_valid_data():
    authority = LegalAuthorityCreate(
        law_name="Pakistan Penal Code",
        provision_type="Section",
        provision_number="302",
    )

    assert authority.law_name == "Pakistan Penal Code"
    assert authority.jurisdiction == "Pakistan"


def test_legal_authority_requires_provision_number():
    with pytest.raises(ValidationError):
        LegalAuthorityCreate(
            law_name="Pakistan Penal Code",
            provision_type="Section",
            provision_number="",
        )


def test_judgment_create_valid_data():
    judgment = JudgmentCreate(
        title="Example Judgment",
        court="Supreme Court of Pakistan",
        decision_date=date(2025, 1, 15),
    )

    assert judgment.title == "Example Judgment"
    assert judgment.decision_date == date(2025, 1, 15)


def test_judgment_rejects_short_title():
    with pytest.raises(ValidationError):
        JudgmentCreate(
            title="AB",
            court="Supreme Court",
        )


def test_precedent_accepts_valid_classification():
    precedent = PrecedentCreate(
        case_id=1,
        legal_issue_id=2,
        judgment_id=3,
        classification="supporting",
        fact_similarity=85,
        issue_similarity=90,
        confidence=0.95,
    )

    assert precedent.classification == "supporting"
    assert precedent.confidence == 0.95


def test_precedent_rejects_invalid_classification():
    with pytest.raises(ValidationError):
        PrecedentCreate(
            case_id=1,
            legal_issue_id=2,
            judgment_id=3,
            classification="irrelevant",
        )


def test_precedent_rejects_out_of_range_similarity():
    with pytest.raises(ValidationError):
        PrecedentCreate(
            case_id=1,
            legal_issue_id=2,
            judgment_id=3,
            classification="adverse",
            fact_similarity=150,
        )


def test_legal_research_create_accepts_config():
    request = LegalResearchCreate(
        research_config={"jurisdiction": "Pakistan"}
    )

    assert request.research_config["jurisdiction"] == "Pakistan"


def test_legal_research_create_allows_empty_config():
    request = LegalResearchCreate()

    assert request.research_config is None


def test_research_status_rejects_invalid_progress():
    with pytest.raises(ValidationError):
        LegalResearchStatusResponse(
            id=1,
            case_id=1,
            user_id=1,
            status="running",
            progress=120,
            current_stage="judgment_search",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )


def test_legal_issue_response_supports_orm_conversion():
    now = datetime.now(timezone.utc)

    orm_object = SimpleNamespace(
        id=1,
        case_id=2,
        ai_analysis_run_id=None,
        title="Contract Breach",
        issue_question="Was the contract breached?",
        description=None,
        category="Contract",
        priority=3,
        confidence=0.90,
        status="identified",
        created_at=now,
        updated_at=now,
    )

    response = LegalIssueResponse.model_validate(orm_object)

    assert response.id == 1
    assert response.title == "Contract Breach"


def test_research_source_response_supports_orm_conversion():
    now = datetime.now(timezone.utc)

    orm_object = SimpleNamespace(
        id=1,
        research_run_id=2,
        source_name="Official Court Website",
        source_type="judgment",
        source_url="https://example.com/judgment",
        content_hash=None,
        verification_status="unverified",
        verification_notes=None,
        accessed_at=now,
        created_at=now,
    )

    response = ResearchSourceResponse.model_validate(orm_object)

    assert response.research_run_id == 2
    assert response.verification_status == "unverified"


def test_research_query_response_supports_orm_conversion():
    now = datetime.now(timezone.utc)

    orm_object = SimpleNamespace(
        id=1,
        research_run_id=2,
        legal_issue_id=None,
        query_text="Pakistani contract law",
        query_type="judgment",
        provider="test_provider",
        results_count=5,
        created_at=now,
    )

    response = ResearchQueryResponse.model_validate(orm_object)

    assert response.query_text == "Pakistani contract law"
    assert response.results_count == 5
