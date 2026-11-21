
import uuid

from fastapi.testclient import TestClient

from main import app
from tests.conftest import TestSessionLocal
from models.case import Case
from models.research_run import ResearchRun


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
