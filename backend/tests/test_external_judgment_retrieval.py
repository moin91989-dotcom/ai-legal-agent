from unittest.mock import MagicMock, patch

from services.legal_research.external_judgment_retrieval import (
    retrieve_and_persist_external_judgment,
)


def valid_response():
    return {
        "id": 187474,
        "title": "Test Case v. Federation",
        "citation": "2023 SCMR 100",
        "court": "Supreme Court of Pakistan",
        "judges": "Judge A, Judge B",
        "case_no": "Civil Petition No. 100 of 2022",
        "date": "2022-11-11",
        "author": "Judge A",
        "url": "https://pakistancaselaw.com/case/187474",
        "body_text": "A" * 500,
        "body_chars_total": 500,
        "body_truncated": False,
    }


def fake_db():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None

    def flush():
        db.add.call_args.args[0].id = 123

    db.flush.side_effect = flush
    return db


@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_retrieve_and_persist_success(mock_get_case):
    mock_get_case.return_value = valid_response()
    db = fake_db()

    result = retrieve_and_persist_external_judgment(db, 187474)

    assert result["success"] is True
    assert result["status"] == "downloaded"
    assert result["judgment_id"] == 123
    assert result["text_length"] == 500

    judgment = db.add.call_args.args[0]
    assert judgment.title == "Test Case v. Federation"
    assert judgment.court == "Supreme Court of Pakistan"
    assert judgment.judgment_text == "A" * 500
    assert judgment.retrieval_status == "downloaded"
    assert judgment.verification_status == "unverified"
    assert judgment.content_hash is not None
    assert len(judgment.content_hash) == 64
    assert judgment.decision_date.isoformat() == "2022-11-11"

    mock_get_case.assert_called_once_with(187474, section="full")


@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_rejects_truncated_judgment(mock_get_case):
    response = valid_response()
    response["body_truncated"] = True
    mock_get_case.return_value = response
    db = fake_db()

    result = retrieve_and_persist_external_judgment(db, 187474)

    assert result["success"] is False
    assert result["status"] == "incomplete_full_text"
    db.add.assert_not_called()
    db.flush.assert_not_called()


@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_rejects_missing_truncation_confirmation(mock_get_case):
    response = valid_response()
    response.pop("body_truncated")
    mock_get_case.return_value = response
    db = fake_db()

    result = retrieve_and_persist_external_judgment(db, 187474)

    assert result["success"] is False
    assert result["status"] == "incomplete_full_text"
    db.add.assert_not_called()


@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_detects_duplicate_content_hash(mock_get_case):
    response = valid_response()
    mock_get_case.return_value = response
    db = fake_db()

    existing_judgment = MagicMock()
    db.query.return_value.filter.return_value.first.side_effect = [
        None, existing_judgment
    ]

    result = retrieve_and_persist_external_judgment(db, 187474)

    assert result["success"] is True
    assert result["status"] == "duplicate"
    assert result["judgment_id"] == existing_judgment.id
    db.add.assert_not_called()
    db.flush.assert_not_called()


@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_rejects_invalid_case_id(mock_get_case):
    db = fake_db()

    result = retrieve_and_persist_external_judgment(db, True)

    assert result["success"] is False
    assert result["status"] == "invalid_case_id"
    mock_get_case.assert_not_called()
    db.add.assert_not_called()


@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_rejects_invalid_mcp_response(mock_get_case):
    mock_get_case.return_value = None
    db = fake_db()

    result = retrieve_and_persist_external_judgment(db, 187474)

    assert result["success"] is False
    assert result["status"] == "invalid_response"
    db.add.assert_not_called()


@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_rejects_missing_body_text(mock_get_case):
    response = valid_response()
    response.pop("body_text")
    mock_get_case.return_value = response
    db = fake_db()

    result = retrieve_and_persist_external_judgment(db, 187474)

    assert result["success"] is False
    assert result["status"] == "missing_full_text"
    db.add.assert_not_called()


@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_rejects_existing_source_with_different_text(mock_get_case):
    mock_get_case.return_value = valid_response()
    db = fake_db()

    existing_judgment = MagicMock()
    existing_judgment.external_case_id = None
    existing_judgment.judgment_text = "A different judgment body"

    db.query.return_value.filter.return_value.first.side_effect = [
        None,
        None,
        existing_judgment,
    ]

    result = retrieve_and_persist_external_judgment(db, 187474)

    assert result["success"] is False
    assert result["status"] == "source_conflict"
    assert result["judgment_id"] == existing_judgment.id
    db.add.assert_not_called()


@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_rejects_source_url_linked_to_different_external_case_id(mock_get_case):
    mock_get_case.return_value = valid_response()
    db = fake_db()

    existing_judgment = MagicMock()
    existing_judgment.id = 987
    existing_judgment.external_case_id = 999999
    existing_judgment.judgment_text = None

    db.query.return_value.filter.return_value.first.side_effect = [
        None,
        None,
        existing_judgment,
    ]

    result = retrieve_and_persist_external_judgment(db, 187474)

    assert result["success"] is False
    assert result["status"] == "external_case_id_conflict"
    assert result["judgment_id"] == 987
    assert existing_judgment.external_case_id == 999999
    db.add.assert_not_called()


@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_propagates_mcp_request_exception(mock_get_case):
    mock_get_case.side_effect = RuntimeError("MCP unavailable")
    db = fake_db()

    try:
        retrieve_and_persist_external_judgment(db, 187474)
        assert False, "Expected MCP exception to propagate"
    except RuntimeError as exc:
        assert str(exc) == "MCP unavailable"

    db.add.assert_not_called()

@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_persists_judgment_in_real_sqlalchemy_session(mock_get_case):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from database import Base
    from models.judgment import Judgment

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[Judgment.__table__])

    TestSession = sessionmaker(bind=engine)
    db = TestSession()

    try:
        mock_get_case.return_value = valid_response()

        first_result = retrieve_and_persist_external_judgment(
            db, 187474
        )
        db.commit()

        assert first_result["success"] is True
        assert first_result["status"] == "downloaded"

        saved = db.query(Judgment).filter(
            Judgment.id == first_result["judgment_id"]
        ).one()

        assert saved.title == "Test Case v. Federation"
        assert saved.judgment_text == "A" * 500
        assert saved.verification_status == "unverified"
        assert saved.retrieval_status == "downloaded"
        assert saved.content_hash is not None

        second_result = retrieve_and_persist_external_judgment(
            db, 187474
        )

        assert second_result["success"] is True
        assert second_result["status"] == "cached"
        mock_get_case.assert_called_once_with(187474, section="full")

        assert db.query(Judgment).count() == 1

    finally:
        db.close()
        Base.metadata.drop_all(engine, tables=[Judgment.__table__])
        engine.dispose()


@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_rejects_mismatched_mcp_case_id(mock_get_case):
    response = valid_response()
    response["id"] = 999999
    mock_get_case.return_value = response
    db = fake_db()

    result = retrieve_and_persist_external_judgment(db, 187474)

    assert result["success"] is False
    assert result["status"] == "case_id_mismatch"
    mock_get_case.assert_called_once_with(187474, section="full")
    db.add.assert_not_called()
    db.flush.assert_not_called()


@patch(
    "services.legal_research.external_judgment_retrieval.get_case"
)
def test_refreshes_incomplete_cached_judgment(mock_get_case):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from database import Base
    from models.judgment import Judgment

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[Judgment.__table__])
    TestSession = sessionmaker(bind=engine)
    db = TestSession()

    try:
        incomplete = Judgment(
            title="Incomplete cached judgment",
            court="Lahore High Court",
            external_case_id=187474,
            source_name="Pakistan Case Law MCP",
            retrieval_status="failed",
            judgment_text="Short text",
            retrieval_attempts=1,
            verification_status="unverified",
        )
        db.add(incomplete)
        db.commit()
        original_id = incomplete.id

        mock_get_case.return_value = valid_response()
        result = retrieve_and_persist_external_judgment(db, 187474)

        assert result["success"] is True
        assert result["status"] == "downloaded"
        assert result["judgment_id"] == original_id

        db.commit()
        saved = db.query(Judgment).filter(
            Judgment.external_case_id == 187474
        ).one()

        assert saved.id == original_id
        assert saved.judgment_text == "A" * 500
        assert saved.retrieval_status == "downloaded"
        assert saved.retrieval_attempts == 2
        assert db.query(Judgment).count() == 1
        mock_get_case.assert_called_once_with(187474, section="full")

    finally:
        db.close()
        Base.metadata.drop_all(engine, tables=[Judgment.__table__])
        engine.dispose()