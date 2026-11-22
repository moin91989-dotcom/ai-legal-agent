import json

import pytest

from services.case_analysis import CaseAnalysisError
from services.legal_research import judgment_analysis


def test_analyze_judgment_returns_structured_analysis(monkeypatch):
    expected = {
        "summary": "The court dismissed the petition.",
        "legal_issues": ["Maintainability"],
        "parties_arguments": ["Petitioner challenged the order."],
        "court_reasoning": "The court examined the record.",
        "holding": "Petition dismissed.",
        "legal_principles": ["Natural justice"],
        "relevant_paragraphs": ["Paragraph 5"],
    }

    monkeypatch.setattr(
        judgment_analysis,
        "_call_groq",
        lambda prompt: json.dumps(expected),
    )

    result = judgment_analysis.analyze_judgment(
        judgment_text="This is a sample judgment. " * 20,
        court="Sindh High Court",
    )

    assert result["summary"] == expected["summary"]
    assert result["court_reasoning"] == expected["court_reasoning"]
    assert result["legal_issues"] == json.dumps(
        expected["legal_issues"],
        ensure_ascii=False,
    )


def test_analyze_judgment_rejects_short_text():
    with pytest.raises(CaseAnalysisError):
        judgment_analysis.analyze_judgment(
            judgment_text="Too short",
            court="Sindh High Court",
        )


def test_analyze_judgment_requires_court():
    with pytest.raises(CaseAnalysisError):
        judgment_analysis.analyze_judgment(
            judgment_text="This is a sample judgment. " * 20,
            court=" ",
        )


def test_analyze_judgment_rejects_oversized_text():
    with pytest.raises(CaseAnalysisError):
        judgment_analysis.analyze_judgment(
            judgment_text="A" * (
                judgment_analysis.MAX_JUDGMENT_CHARS + 1
            ),
            court="Lahore High Court",
        )


def test_analyze_judgment_rejects_missing_summary(monkeypatch):
    response = {
        "summary": "",
        "legal_issues": [],
        "parties_arguments": [],
        "court_reasoning": "",
        "holding": "",
        "legal_principles": [],
        "relevant_paragraphs": [],
    }

    monkeypatch.setattr(
        judgment_analysis,
        "_call_groq",
        lambda prompt: json.dumps(response),
    )

    with pytest.raises(CaseAnalysisError):
        judgment_analysis.analyze_judgment(
            judgment_text="This is a sample judgment. " * 20,
            court="Islamabad High Court",
        )


def test_analyze_judgment_handles_ai_failure(monkeypatch):
    def fail_call(prompt):
        raise RuntimeError("AI service unavailable")

    monkeypatch.setattr(
        judgment_analysis,
        "_call_groq",
        fail_call,
    )

    with pytest.raises(CaseAnalysisError):
        judgment_analysis.analyze_judgment(
            judgment_text="This is a sample judgment. " * 20,
            court="Supreme Court of Pakistan",
        )
