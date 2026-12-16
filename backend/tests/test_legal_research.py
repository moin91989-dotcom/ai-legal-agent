
import uuid

from fastapi.testclient import TestClient

from main import app
from tests.conftest import TestSessionLocal
from models.case import Case
from models.research_run import ResearchRun
from models.judgment import Judgment
from models.judgment_analysis import JudgmentAnalysis


client = TestClient(app)


def _unique_email():
    return f"research_{uuid.uuid4().hex[:10]}@example.com"


def _register_and_login():
    email = _unique_email()
    password = "TestPassword123!"

    register_resp = client.post(
        "/auth/register",
        json={
            "name": "Research Test User",
            "email": email,
            "password": password,
        },
    )
    assert register_resp.status_code == 200, register_resp.text

    login_resp = client.post(
        "/auth/login",
        data={
            "username": email,
            "password": password,
        },
    )
    assert login_resp.status_code == 200, login_resp.text

    return register_resp.json()["user_id"], login_resp.json()["access_token"]


def _create_case(token):
    response = client.post(
        "/cases/",
        params={"case_name": "Legal Research Test Case"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200, response.text
    return response.json()["case_id"]


def _start_research(token, case_id):
    return client.post(
        f"/cases/{case_id}/legal-research",
        headers={"Authorization": f"Bearer {token}"},
        json={
    "research_config": {"jurisdiction": "Pakistan"},
        },
    )


def test_start_research_as_case_owner_succeeds():
    user_id, token = _register_and_login()
    case_id = _create_case(token)

    response = _start_research(token, case_id)

    assert response.status_code == 201, response.text

    body = response.json()

    assert body["case_id"] == case_id
    assert body["user_id"] == user_id
    assert body["status"] == "queued"
    assert body["progress"] == 0

    db = TestSessionLocal()
    try:
        research_run = (
            db.query(ResearchRun)
            .filter(ResearchRun.id == body["id"])
            .first()
        )

        assert research_run is not None
        assert research_run.case_id == case_id
        assert research_run.user_id == user_id
        assert research_run.status == "queued"
        assert research_run.current_stage == "queued"
        assert research_run.research_config is not None
    finally:
        db.close()


def test_start_research_without_auth_is_rejected():
    _, token = _register_and_login()
    case_id = _create_case(token)

    response = client.post(
        f"/cases/{case_id}/legal-research",
        json={},
    )

    assert response.status_code == 401


def test_start_research_for_another_users_case_is_rejected():
    _, owner_token = _register_and_login()
    case_id = _create_case(owner_token)

    _, other_token = _register_and_login()

    response = _start_research(other_token, case_id)

    assert response.status_code == 404


def test_start_research_for_deleted_case_is_rejected():
    _, token = _register_and_login()
    case_id = _create_case(token)

    db = TestSessionLocal()
    try:
        case = db.query(Case).filter(Case.id == case_id).first()
        assert case is not None

        case.is_deleted = True
        db.commit()
    finally:
        db.close()

    response = _start_research(token, case_id)

    assert response.status_code == 404


def test_get_research_status_as_owner_succeeds():
    _, token = _register_and_login()
    case_id = _create_case(token)

    create_response = _start_research(token, case_id)
    assert create_response.status_code == 201, create_response.text

    research_run_id = create_response.json()["id"]

    response = client.get(
        f"/legal-research/{research_run_id}/status",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text

    body = response.json()

    assert body["id"] == research_run_id
    assert body["case_id"] == case_id
    assert body["status"] == "queued"
    assert body["progress"] == 0


def test_get_research_status_without_auth_is_rejected():
    _, token = _register_and_login()
    case_id = _create_case(token)

    create_response = _start_research(token, case_id)
    assert create_response.status_code == 201, create_response.text

    research_run_id = create_response.json()["id"]

    response = client.get(
        f"/legal-research/{research_run_id}/status"
    )

    assert response.status_code == 401


def test_get_another_users_research_status_is_rejected():
    _, owner_token = _register_and_login()
    case_id = _create_case(owner_token)

    create_response = _start_research(owner_token, case_id)
    assert create_response.status_code == 201, create_response.text

    research_run_id = create_response.json()["id"]

    _, other_token = _register_and_login()

    response = client.get(
        f"/legal-research/{research_run_id}/status",
        headers={"Authorization": f"Bearer {other_token}"},
    )

    assert response.status_code == 404
from models.judgment import Judgment


def test_search_judgments_as_authenticated_user():
    _, token = _register_and_login()
    marker = uuid.uuid4().hex[:10]

    db = TestSessionLocal()
    try:
        judgment = Judgment(
            title=f"Constitutional Petition Test {marker}",
            case_number=f"TEST-{marker}",
            citation=f"2026 SHC {marker}",
            court="Sindh High Court",
            source_name="Sindh High Court",
            verification_status="unverified",
        )
        db.add(judgment)
        db.commit()
    finally:
        db.close()

    response = client.get(
        "/judgments/search",
        params={"q": marker},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text
    results = response.json()
    assert len(results) == 1
    assert results[0]["case_number"] == f"TEST-{marker}"
    assert results[0]["verification_status"] == "unverified"


def test_search_judgments_with_court_filter():
    _, token = _register_and_login()
    marker = uuid.uuid4().hex[:10]

    db = TestSessionLocal()
    try:
        db.add(
            Judgment(
                title=f"High Court Filter Test {marker}",
                case_number=f"FILTER-{marker}",
                court="Sindh High Court",
                source_name="Sindh High Court",
                verification_status="unverified",
            )
        )
        db.commit()
    finally:
        db.close()

    response = client.get(
        "/judgments/search",
        params={"q": marker, "court": "Sindh High Court"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text
    assert len(response.json()) == 1


def test_search_judgments_without_auth_is_rejected():
    response = client.get("/judgments/search")

    assert response.status_code == 401
from models.judgment_analysis import JudgmentAnalysis


def test_analyze_judgment_saves_analysis(monkeypatch):
    _, token = _register_and_login()
    marker = uuid.uuid4().hex[:10]

    expected = {
        "summary": "The petition was dismissed.",
        "legal_issues": '["Maintainability"]',
        "parties_arguments": '["Petitioner challenged the order."]',
        "court_reasoning": "The court examined the evidence.",
        "holding": "Petition dismissed.",
        "legal_principles": '["Natural justice"]',
        "relevant_paragraphs": '["Paragraph 5"]',
    }

    monkeypatch.setattr(
        "api.legal_research.run_judgment_analysis",
        lambda **kwargs: expected,
    )

    db = TestSessionLocal()
    try:
        judgment = Judgment(
            title=f"Analysis Test {marker}",
            court="Lahore High Court",
            judgment_text="Sample judgment text. " * 30,
            source_name="Test Source",
            verification_status="unverified",
        )
        db.add(judgment)
        db.commit()
        judgment_id = judgment.id
    finally:
        db.close()

    response = client.post(
        f"/judgments/{judgment_id}/analyze",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text
    data = response.json()

    assert data["judgment_id"] == judgment_id
    assert data["court"] == "Lahore High Court"
    assert data["summary"] == expected["summary"]
    assert data["legal_issues"] == ["Maintainability"]
    assert data["analysis_status"] == "completed"

    db = TestSessionLocal()
    try:
        saved = (
            db.query(JudgmentAnalysis)
            .filter(JudgmentAnalysis.judgment_id == judgment_id)
            .first()
        )
        assert saved is not None
        assert saved.summary == expected["summary"]
    finally:
        db.close()


def test_analyze_missing_judgment_returns_404():
    _, token = _register_and_login()

    response = client.post(
        "/judgments/999999999/analyze",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404


def test_analyze_judgment_without_text_returns_422():
    _, token = _register_and_login()
    marker = uuid.uuid4().hex[:10]

    db = TestSessionLocal()
    try:
        judgment = Judgment(
            title=f"Empty Judgment {marker}",
            court="Sindh High Court",
            judgment_text=None,
            source_name="Test Source",
            verification_status="unverified",
        )
        db.add(judgment)
        db.commit()
        judgment_id = judgment.id
    finally:
        db.close()

    response = client.post(
        f"/judgments/{judgment_id}/analyze",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 422


def test_analyze_judgment_without_auth_is_rejected():
    response = client.post("/judgments/1/analyze")

    assert response.status_code == 401


# Pakistan Case Law MCP API tests

def test_caselaw_search_requires_authentication():
    response = client.get("/caselaw/search?q=constitutional rights")
    assert response.status_code == 401


def test_caselaw_search_authenticated(monkeypatch):
    import api.legal_research as legal_api

    _, token = _register_and_login()
    expected = {"total": 1, "items": [{"id": 123}]}
    captured = {}

    def fake_search(**kwargs):
        captured.update(kwargs)
        return expected

    monkeypatch.setattr(legal_api.case_law_mcp, "search_cases", fake_search)

    response = client.get(
        "/caselaw/search",
        params={
            "q": "constitutional rights",
            "court": "Supreme Court",
            "year_from": 2020,
            "year_to": 2026,
            "limit": 5,
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text
    assert response.json() == expected
    assert captured["query"] == "constitutional rights"
    assert captured["court"] == "Supreme Court"
    assert captured["limit"] == 5


def test_caselaw_search_rejects_invalid_filters():
    _, token = _register_and_login()
    headers = {"Authorization": f"Bearer {token}"}

    response = client.get(
        "/caselaw/search",
        params={"q": "constitutional rights", "sort": "invalid"},
        headers=headers,
    )
    assert response.status_code == 422

    response = client.get(
        "/caselaw/search",
        params={
            "q": "constitutional rights",
            "year_from": 2025,
            "year_to": 2020,
        },
        headers=headers,
    )
    assert response.status_code == 422


def test_caselaw_all_seven_routes(monkeypatch):
    import api.legal_research as legal_api

    _, token = _register_and_login()
    headers = {"Authorization": f"Bearer {token}"}
    calls = []

    def fake_provider(**kwargs):
        calls.append(kwargs)
        return {"items": [], "ok": True}

    for name in (
        "search_cases",
        "search_legal_questions",
        "lookup_citation",
        "get_case",
        "get_case_citations",
        "get_cases_citing",
        "get_most_cited_cases",
    ):
        monkeypatch.setattr(
            legal_api.case_law_mcp, name, fake_provider
        )

    requests = [
        ("GET", "/caselaw/search", {"q": "constitutional rights"}),
        ("GET", "/caselaw/search-questions", {"q": "delay in FIR"}),
        ("GET", "/caselaw/citations/lookup", {"journal": "SCMR"}),
        ("GET", "/caselaw/cases/123", {}),
        ("GET", "/caselaw/cases/123/citations", {}),
        ("GET", "/caselaw/cases/123/cited-by", {}),
        ("GET", "/caselaw/most-cited", {}),
    ]

    for method, url, params in requests:
        response = client.request(
            method, url, params=params, headers=headers
        )
        assert response.status_code == 200, f"{url}: {response.text}"
        assert response.json()["ok"] is True

    assert len(calls) == 7


def test_caselaw_provider_error_returns_502(monkeypatch):
    import api.legal_research as legal_api

    _, token = _register_and_login()

    def fail_search(**kwargs):
        raise legal_api.case_law_mcp.PakistanCaseLawMCPError(
            "Provider unavailable"
        )

    monkeypatch.setattr(
        legal_api.case_law_mcp, "search_cases", fail_search
    )

    response = client.get(
        "/caselaw/search",
        params={"q": "constitutional rights"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 502
    assert "Provider unavailable" in response.json()["detail"]

def test_fsc_shariat_endpoint_returns_live_records(monkeypatch):
    import api.legal_research as legal_api

    _, token = _register_and_login()
    expected = [{"case_number": "Sh.P.NO.10/I of 2023"}]
    monkeypatch.setattr(
        legal_api.fsc_judgments,
        "fetch_fsc_shariat_records",
        lambda: expected,
    )

    response = client.get(
        "/fsc/shariat",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == expected


def test_fsc_criminal_endpoint_passes_filters(monkeypatch):
    import api.legal_research as legal_api

    _, token = _register_and_login()
    captured = {}

    def fake_provider(**kwargs):
        captured.update(kwargs)
        return [{"case_number": "Criminal Appeal No.01/K OF 2022"}]

    monkeypatch.setattr(
        legal_api.fsc_judgments,
        "fetch_fsc_criminal_records",
        fake_provider,
    )

    response = client.get(
        "/fsc/criminal",
        params={
            "case_number": "Appeal 01",
            "party_name": "Azmat Khan",
            "judge_name": "Anwer",
            "year": "2026",
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert captured["case_number"] == "Appeal 01"
    assert captured["party_name"] == "Azmat Khan"
    assert captured["judge_name"] == "Anwer"
    assert captured["year"] == "2026"


def test_fsc_endpoints_require_authentication():
    assert client.get("/fsc/shariat").status_code == 401
    assert client.get("/fsc/criminal").status_code == 401


def test_fsc_provider_error_returns_502(monkeypatch):
    import api.legal_research as legal_api

    _, token = _register_and_login()

    def fail_provider(**kwargs):
        raise legal_api.fsc_judgments.FSCJudgmentError(
            "FSC unavailable"
        )

    monkeypatch.setattr(
        legal_api.fsc_judgments,
        "fetch_fsc_criminal_records",
        fail_provider,
    )

    response = client.get(
        "/fsc/criminal",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 502
    assert "FSC unavailable" in response.json()["detail"]

def _create_report_run(user_id, case_id):
    db = TestSessionLocal()
    try:
        research_run = ResearchRun(
            case_id=case_id,
            user_id=user_id,
            status="completed",
            progress=100,
            current_stage="completed",
        )
        db.add(research_run)
        db.commit()
        db.refresh(research_run)
        return research_run.id
    finally:
        db.close()


def test_get_research_report_as_owner_succeeds():
    user_id, token = _register_and_login()
    case_id = _create_case(token)
    research_run_id = _create_report_run(user_id, case_id)

    response = client.get(
        f"/legal-research/{research_run_id}/report",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["research_run"]["id"] == research_run_id
    assert body["research_run"]["case_id"] == case_id
    assert body["research_run"]["status"] == "completed"
    assert isinstance(body["legal_issues"], list)
    assert isinstance(body["legal_authorities"], list)
    assert isinstance(body["judgments"], list)
    assert isinstance(body["precedents"], list)
    assert isinstance(body["research_sources"], list)
    assert isinstance(body["research_queries"], list)
    assert "generated_at" in body


def test_get_research_report_without_auth_is_rejected():
    response = client.get("/legal-research/1/report")
    assert response.status_code == 401


def test_get_another_users_research_report_is_rejected():
    owner_id, owner_token = _register_and_login()
    case_id = _create_case(owner_token)
    research_run_id = _create_report_run(owner_id, case_id)

    _, other_token = _register_and_login()
    response = client.get(
        f"/legal-research/{research_run_id}/report",
        headers={"Authorization": f"Bearer {other_token}"},
    )

    assert response.status_code == 404

def test_research_report_includes_only_current_run_judgment_analyses():
    user_id, token = _register_and_login()
    case_id = _create_case(token)
    research_run_id = _create_report_run(user_id, case_id)
    other_run_id = _create_report_run(user_id, case_id)

    db = TestSessionLocal()
    try:
        judgment = Judgment(
            title="Fair Trial Constitutional Judgment",
            citation="2024 SCMR 100",
            court="Supreme Court of Pakistan",
            judgment_text=(
                "The right to fair trial and due process "
                "must be protected by courts. " * 20
            ),
            verification_status="unverified",
        )
        db.add(judgment)
        db.commit()
        db.refresh(judgment)
        judgment_id = judgment.id

        db.add_all([
            JudgmentAnalysis(
                judgment_id=judgment_id,
                research_run_id=research_run_id,
                summary="Analysis belonging to this research run.",
                legal_issues="Fair trial and due process.",
                holding="Fair trial protections must be respected.",
                analysis_status="completed",
            ),
            JudgmentAnalysis(
                judgment_id=judgment_id,
                research_run_id=other_run_id,
                summary="Analysis belonging to another research run.",
                legal_issues="Different research context.",
                holding="Different holding.",
                analysis_status="completed",
            ),
        ])
        db.commit()
    finally:
        db.close()

    response = client.get(
        f"/legal-research/{research_run_id}/report",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text
    body = response.json()

    assert len(body["judgment_analyses"]) == 1
    analysis = body["judgment_analyses"][0]
    assert analysis["judgment_id"] == judgment_id
    assert analysis["summary"] == "Analysis belonging to this research run."
    assert analysis["analysis_status"] == "completed"
    assert analysis["legal_issue_id"] is None

def test_get_latest_research_run_returns_most_recent_run():
    user_id, token = _register_and_login()
    case_id = _create_case(token)

    first_run_id = _create_report_run(user_id, case_id)
    latest_run_id = _create_report_run(user_id, case_id)

    response = client.get(
        f"/cases/{case_id}/legal-research/latest",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["id"] == latest_run_id
    assert response.json()["id"] != first_run_id
    assert response.json()["case_id"] == case_id


def test_get_latest_research_run_without_auth_is_rejected():
    user_id, token = _register_and_login()
    case_id = _create_case(token)
    _create_report_run(user_id, case_id)

    response = client.get(
        f"/cases/{case_id}/legal-research/latest"
    )

    assert response.status_code == 401


def test_get_latest_research_run_without_existing_run_returns_404():
    _, token = _register_and_login()
    case_id = _create_case(token)

    response = client.get(
        f"/cases/{case_id}/legal-research/latest",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404


def test_multiple_research_runs_for_same_case_are_allowed():
    user_id, token = _register_and_login()
    case_id = _create_case(token)

    first_response = _start_research(token, case_id)
    second_response = _start_research(token, case_id)

    assert first_response.status_code == 201, first_response.text
    assert second_response.status_code == 201, second_response.text

    first_run_id = first_response.json()["id"]
    second_run_id = second_response.json()["id"]

    assert first_run_id != second_run_id

    db = TestSessionLocal()
    try:
        runs = (
            db.query(ResearchRun)
            .filter(
                ResearchRun.case_id == case_id,
                ResearchRun.user_id == user_id,
                ResearchRun.id.in_([first_run_id, second_run_id]),
            )
            .all()
        )

        assert len(runs) == 2
        assert {run.id for run in runs} == {
            first_run_id,
            second_run_id,
        }
    finally:
        db.close()

def test_two_cases_keep_research_reports_and_latest_runs_isolated():
    user_id, token = _register_and_login()

    case_a_id = _create_case(token)
    case_b_id = _create_case(token)
    assert case_a_id != case_b_id

    run_a_id = _create_report_run(user_id, case_a_id)
    run_b_id = _create_report_run(user_id, case_b_id)

    db = TestSessionLocal()
    try:
        judgment = Judgment(
            title="Multi-case isolation test judgment",
            citation="2025 SCMR 200",
            court="Supreme Court of Pakistan",
            judgment_text=(
                "This judgment is used to test case-level "
                "research isolation. " * 20
            ),
            verification_status="unverified",
        )
        db.add(judgment)
        db.commit()
        db.refresh(judgment)

        db.add_all([
            JudgmentAnalysis(
                judgment_id=judgment.id,
                research_run_id=run_a_id,
                summary="Analysis belonging only to Case A.",
                legal_issues="Case A issue.",
                holding="Case A holding.",
                analysis_status="completed",
            ),
            JudgmentAnalysis(
                judgment_id=judgment.id,
                research_run_id=run_b_id,
                summary="Analysis belonging only to Case B.",
                legal_issues="Case B issue.",
                holding="Case B holding.",
                analysis_status="completed",
            ),
        ])
        db.commit()
    finally:
        db.close()

    headers = {"Authorization": f"Bearer {token}"}

    report_a = client.get(
        f"/legal-research/{run_a_id}/report",
        headers=headers,
    )
    report_b = client.get(
        f"/legal-research/{run_b_id}/report",
        headers=headers,
    )

    assert report_a.status_code == 200, report_a.text
    assert report_b.status_code == 200, report_b.text

    body_a = report_a.json()
    body_b = report_b.json()

    assert body_a["research_run"]["case_id"] == case_a_id
    assert body_b["research_run"]["case_id"] == case_b_id

    assert [
        item["summary"] for item in body_a["judgment_analyses"]
    ] == ["Analysis belonging only to Case A."]

    assert [
        item["summary"] for item in body_b["judgment_analyses"]
    ] == ["Analysis belonging only to Case B."]

    latest_a = client.get(
        f"/cases/{case_a_id}/legal-research/latest",
        headers=headers,
    )
    latest_b = client.get(
        f"/cases/{case_b_id}/legal-research/latest",
        headers=headers,
    )

    assert latest_a.status_code == 200, latest_a.text
    assert latest_b.status_code == 200, latest_b.text

    assert latest_a.json()["id"] == run_a_id
    assert latest_b.json()["id"] == run_b_id
    assert latest_a.json()["case_id"] == case_a_id
    assert latest_b.json()["case_id"] == case_b_id
