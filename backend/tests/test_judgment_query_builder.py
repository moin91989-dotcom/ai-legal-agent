import pytest

from services.case_analysis import CaseAnalysisError
from services.legal_research import judgment_query_builder as builder


def test_rejects_empty_issues():
    with pytest.raises(CaseAnalysisError):
        builder.build_judgment_search_queries([])


def test_rejects_more_than_maximum_issues():
    issues = [
        {"issue_question": f"Legal issue {i}"}
        for i in range(21)
    ]

    with pytest.raises(CaseAnalysisError):
        builder.build_judgment_search_queries(issues)


def test_rejects_non_dictionary_issue():
    with pytest.raises(CaseAnalysisError):
        builder.build_judgment_search_queries(["invalid"])


def test_rejects_issue_without_question():
    with pytest.raises(CaseAnalysisError):
        builder.build_judgment_search_queries([{}])


def test_generates_judgment_queries(monkeypatch):
    mock_response = {
        "queries": [
            {
                "issue_index": 0,
                "query_text": "Pakistan Supreme Court Article 10A fair trial",
                "query_type": "judgment",
            }
        ]
    }

    monkeypatch.setattr(
        builder,
        "_call_groq",
        lambda prompt: '{"queries": []}',
    )
    monkeypatch.setattr(
        builder,
        "_extract_json",
        lambda content: mock_response,
    )

    result = builder.build_judgment_search_queries([
        {"issue_question": "Whether the right to fair trial was violated?"}
    ])

    assert len(result) == 1
    assert result[0]["issue_index"] == 0
    assert result[0]["query_type"] == "judgment"


def test_removes_duplicate_queries():
    response = {
        "queries": [
            {
                "issue_index": 0,
                "query_text": "Pakistan Supreme Court fair trial",
                "query_type": "judgment",
            },
            {
                "issue_index": 0,
                "query_text": "  Pakistan Supreme Court fair trial  ",
                "query_type": "judgment",
            },
        ]
    }

    result = builder._validate_judgment_queries(response, 1)

    assert len(result) == 1


def test_limits_queries_per_issue():
    response = {
        "queries": [
            {
                "issue_index": 0,
                "query_text": f"Pakistan judgment search {i}",
                "query_type": "judgment",
            }
            for i in range(10)
        ]
    }

    result = builder._validate_judgment_queries(response, 1)

    assert len(result) == 5


def test_rejects_invalid_query_type():
    response = {
        "queries": [
            {
                "issue_index": 0,
                "query_text": "Pakistan legal search",
                "query_type": "legislation",
            }
        ]
    }

    result = builder._validate_judgment_queries(response, 1)

    assert result == []


def test_rejects_invalid_issue_index():
    response = {
        "queries": [
            {
                "issue_index": 5,
                "query_text": "Pakistan judgment search",
                "query_type": "judgment",
            }
        ]
    }

    result = builder._validate_judgment_queries(response, 1)

    assert result == []


def test_rejects_boolean_issue_index():
    response = {
        "queries": [
            {
                "issue_index": True,
                "query_text": "Pakistan judgment search",
                "query_type": "judgment",
            }
        ]
    }

    result = builder._validate_judgment_queries(response, 1)

    assert result == []

def test_accepts_query_at_maximum_length():
    response = {
        "queries": [
            {
                "issue_index": 0,
                "query_text": "A" * builder.MAX_QUERY_LENGTH,
                "query_type": "judgment",
            }
        ]
    }

    result = builder._validate_judgment_queries(response, 1)

    assert len(result) == 1
    assert len(result[0]["query_text"]) == builder.MAX_QUERY_LENGTH


def test_rejects_query_above_maximum_length():
    response = {
        "queries": [
            {
                "issue_index": 0,
                "query_text": "A" * (builder.MAX_QUERY_LENGTH + 1),
                "query_type": "judgment",
            }
        ]
    }

    result = builder._validate_judgment_queries(response, 1)

    assert result == []
