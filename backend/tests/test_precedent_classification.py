import json

import pytest

from services.case_analysis import CaseAnalysisError
from services.legal_research import precedent_classification


def valid_result():
    return {
        "classification": "supporting",
        "reasoning": "The prior judgment supports the legal position on this issue.",
        "fact_similarity": 75,
        "issue_similarity": 90,
        "confidence": 0.85,
    }


def test_validate_classification_accepts_valid_result():
    result = precedent_classification._validate_precedent_classification(
        valid_result()
    )

    assert result["classification"] == "supporting"
    assert result["fact_similarity"] == 75.0
    assert result["issue_similarity"] == 90.0
    assert result["confidence"] == 0.85


def test_validate_classification_rejects_unknown_classification():
    data = valid_result()
    data["classification"] = "binding"

    with pytest.raises(CaseAnalysisError, match="Unsupported"):
        precedent_classification._validate_precedent_classification(data)


@pytest.mark.parametrize("field", ["fact_similarity", "issue_similarity"])
@pytest.mark.parametrize("value", [-1, 101, True, float("nan"), float("inf")])
def test_validate_classification_rejects_invalid_similarity(field, value):
    data = valid_result()
    data[field] = value

    with pytest.raises(CaseAnalysisError, match="score"):
        precedent_classification._validate_precedent_classification(data)


@pytest.mark.parametrize("value", [-0.1, 1.1, True, float("nan"), float("inf")])
def test_validate_classification_rejects_invalid_confidence(value):
    data = valid_result()
    data["confidence"] = value

    with pytest.raises(CaseAnalysisError, match="confidence"):
        precedent_classification._validate_precedent_classification(data)


def test_validate_classification_rejects_missing_reasoning():
    data = valid_result()
    data["reasoning"] = "Too short"

    with pytest.raises(CaseAnalysisError, match="reasoning"):
        precedent_classification._validate_precedent_classification(data)


def test_classifier_uses_supplied_context_and_validates_response(monkeypatch):
    captured = []

    def fake_groq(prompt):
        captured.append(prompt)
        return json.dumps(valid_result())

    monkeypatch.setattr(precedent_classification, "_call_groq", fake_groq)

    result = precedent_classification.classify_precedent(
        case_context={"description": "Tax assessment dispute"},
        issue_context={"title": "Unexplained bank credits"},
        judgment_metadata={"title": "Prior tax judgment"},
        judgment_analysis={
            "summary": "The court examined the tax assessment dispute.",
            "holding": "The assessment was set aside.",
            "parties_arguments": ["The taxpayer disputed the addition."],
        },
    )

    assert result["classification"] == "supporting"
    assert len(captured) == 1
    assert "established fact" in captured[0]
    assert "Do not infer that a judgment is binding" in captured[0]


def test_classifier_rejects_insufficient_judgment_analysis(monkeypatch):
    def fail_if_called(prompt):
        pytest.fail("Groq must not be called with insufficient evidence")

    monkeypatch.setattr(precedent_classification, "_call_groq", fail_if_called)

    with pytest.raises(CaseAnalysisError, match="summary"):
        precedent_classification.classify_precedent(
            case_context={},
            issue_context={},
            judgment_metadata={},
            judgment_analysis={"summary": "Short", "holding": "Some holding"},
        )

def test_classifier_bounds_oversized_context_before_groq(monkeypatch):
    captured = []

    def fake_groq(prompt):
        captured.append(prompt)
        return json.dumps(valid_result())

    monkeypatch.setattr(precedent_classification, "_call_groq", fake_groq)

    result = precedent_classification.classify_precedent(
        case_context={
            "case_name": "C" * 1000,
            "description": "D" * 10000,
            "claims": [
                {
                    "claim_type": "A" * 500,
                    "claim_text": "T" * 5000,
                    "source_snippet": "S" * 5000,
                }
                for _ in range(15)
            ],
        },
        issue_context={
            "title": "I" * 2000,
            "description": "E" * 5000,
        },
        judgment_metadata={
            "title": "J" * 2000,
            "citation": "C" * 2000,
        },
        judgment_analysis={
            "summary": "A sufficiently detailed summary. " + "S" * 10000,
            "legal_issues": "L" * 10000,
            "parties_arguments": "P" * 10000,
            "court_reasoning": "R" * 10000,
            "holding": "A valid holding. " + "H" * 10000,
            "legal_principles": "P" * 10000,
            "relevant_paragraphs": "R" * 10000,
        },
    )

    assert result["classification"] == "supporting"
    assert len(captured) == 1
    assert len(captured[0]) < 60000
    assert "C" * 1000 not in captured[0]
