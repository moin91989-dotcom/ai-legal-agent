import pytest

from services.case_analysis import CaseAnalysisError
from services.legal_research import query_builder


def test_rejects_empty_issues():
    with pytest.raises(CaseAnalysisError):
        query_builder.build_legal_search_queries([])


def test_rejects_more_than_maximum_issues():
    issues = [
        {"issue_question": f"Legal issue {i}"}
        for i in range(21)
    ]

    with pytest.raises(CaseAnalysisError):
        query_builder.build_legal_search_queries(issues)


def test_rejects_non_dictionary_issue():
    with pytest.raises(CaseAnalysisError):
        query_builder.build_legal_search_queries(["invalid"])


def test_rejects_issue_without_question():
    with pytest.raises(CaseAnalysisError):
        query_builder.build_legal_search_queries([{}])


def test_generates_legal_queries(monkeypatch):
    mock_response = {
        "queries": [
            {
                "issue_index": 0,
                "query_text": "Pakistan constitutional law fundamental rights",
                "query_type": "legislation",
            }
        ]
    }

    monkeypatch.setattr(
        query_builder,
        "_call_groq",
        lambda prompt: '{"queries": []}',
    )

    monkeypatch.setattr(
        query_builder,
        "_extract_json",
        lambda content: mock_response,
    )

    result = query_builder.build_legal_search_queries([
        {"issue_question": "Whether fundamental rights were violated?"}
    ])

    assert len(result) == 1
    assert result[0]["issue_index"] == 0
    assert result[0]["query_type"] == "legislation"


def test_removes_duplicate_queries():
    response = {
        "queries": [
            {
                "issue_index": 0,
                "query_text": "Pakistan constitutional law",
                "query_type": "legislation",
            },
            {
                "issue_index": 0,
                "query_text": "  Pakistan constitutional law  ",
                "query_type": "legislation",
            },
        ]
    }

    result = query_builder._validate_queries(response, 1)

    assert len(result) == 1


def test_limits_queries_per_issue():
    response = {
        "queries": [
            {
                "issue_index": 0,
                "query_text": f"Legal search query {i}",
                "query_type": "legislation",
            }
            for i in range(10)
        ]
    }

    result = query_builder._validate_queries(response, 1)

    assert len(result) == 5


def test_rejects_invalid_query_type():
    response = {
        "queries": [
            {
                "issue_index": 0,
                "query_text": "Pakistan legal search",
                "query_type": "judgment",
            }
        ]
    }

    result = query_builder._validate_queries(response, 1)

    assert result == []


def test_rejects_invalid_issue_index():
    response = {
        "queries": [
            {
                "issue_index": 5,
                "query_text": "Pakistan legal search",
                "query_type": "legislation",
            }
        ]
    }

    result = query_builder._validate_queries(response, 1)

    assert result == []
