import pytest

from services.case_analysis import CaseAnalysisError
from services.legal_research import issue_identification as service


def test_identifies_legal_issues(monkeypatch):
    response = {
        "issues": [{
            "title": "Breach of contract",
            "issue_question": "Whether the defendant breached the contract?",
            "description": "The supplied facts indicate non-performance.",
            "category": "Contract",
            "priority": 2,
            "confidence": 0.9
        }]
    }

    monkeypatch.setattr(
        service,
        "_call_groq",
        lambda prompt: '{"issues": []}'
    )
    monkeypatch.setattr(
        service,
        "_extract_json",
        lambda content: response
    )

    result = service.identify_legal_issues("Contract was not performed.")

    assert len(result) == 1
    assert result[0]["title"] == "Breach of contract"
    assert result[0]["priority"] == 2
    assert result[0]["confidence"] == 0.9


def test_rejects_empty_context():
    with pytest.raises(CaseAnalysisError):
        service.identify_legal_issues("   ")


def test_rejects_non_string_context():
    with pytest.raises(CaseAnalysisError):
        service.identify_legal_issues(None)


def test_rejects_invalid_priority(monkeypatch):
    response = {
        "issues": [{
            "title": "Contract dispute",
            "issue_question": "Was the contract breached?",
            "description": "Test",
            "category": "Contract",
            "priority": 9,
            "confidence": 0.8
        }]
    }

    monkeypatch.setattr(service, "_call_groq", lambda prompt: "test")
    monkeypatch.setattr(service, "_extract_json", lambda content: response)

    with pytest.raises(CaseAnalysisError):
        service.identify_legal_issues("Contract dispute facts.")


def test_rejects_invalid_confidence(monkeypatch):
    response = {
        "issues": [{
            "title": "Contract dispute",
            "issue_question": "Was the contract breached?",
            "description": "Test",
            "category": "Contract",
            "priority": 2,
            "confidence": 1.5
        }]
    }

    monkeypatch.setattr(service, "_call_groq", lambda prompt: "test")
    monkeypatch.setattr(service, "_extract_json", lambda content: response)

    with pytest.raises(CaseAnalysisError):
        service.identify_legal_issues("Contract dispute facts.")


def test_removes_duplicate_issues(monkeypatch):
    issue = {
        "title": "Contract dispute",
        "issue_question": "Was the contract breached?",
        "description": "Test",
        "category": "Contract",
        "priority": 2,
        "confidence": 0.8
    }

    response = {"issues": [issue, issue]}

    monkeypatch.setattr(service, "_call_groq", lambda prompt: "test")
    monkeypatch.setattr(service, "_extract_json", lambda content: response)

    result = service.identify_legal_issues("Contract dispute facts.")

    assert len(result) == 1


def test_accepts_empty_issue_list(monkeypatch):
    monkeypatch.setattr(service, "_call_groq", lambda prompt: "test")
    monkeypatch.setattr(
        service,
        "_extract_json",
        lambda content: {"issues": []}
    )

    result = service.identify_legal_issues("Insufficient case information.")

    assert result == []
