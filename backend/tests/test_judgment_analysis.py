import json

import pytest

from services.case_analysis import CaseAnalysisError
from services.legal_research import judgment_analysis


def test_analysis_prompts_distinguish_allegations_from_established_facts(monkeypatch):
    prompts = []

    response = {
        "summary": "Judgment summary.",
        "legal_issues": [],
        "parties_arguments": [],
        "court_reasoning": "",
        "holding": "",
        "legal_principles": [],
        "relevant_paragraphs": [],
    }

    def fake_groq(prompt, **kwargs):
        prompts.append(prompt)
        return json.dumps(response)

    monkeypatch.setattr(judgment_analysis, "_call_groq", fake_groq)

    judgment_analysis.analyze_judgment(
        judgment_text="This is a sample judgment. " * 20,
        court="Supreme Court of Pakistan",
    )

    long_text = "This is a judgment paragraph. " * 1800
    judgment_analysis.analyze_judgment(
        judgment_text=long_text,
        court="Supreme Court of Pakistan",
    )

    assert len(prompts) >= 3

    for prompt in (prompts[0], prompts[-1]):
        normalized_prompt = " ".join(prompt.split())
        assert "established fact" in normalized_prompt
        assert "expressly accepts or finds it to be true" in normalized_prompt


def test_validate_analysis_rejects_oversized_lists():
    data = {
        "summary": "Judgment summary.",
        "legal_issues": ["Issue"] * 31,
        "parties_arguments": [],
        "court_reasoning": "",
        "holding": "",
        "legal_principles": [],
        "relevant_paragraphs": [],
    }

    with pytest.raises(CaseAnalysisError, match="Too many items"):
        judgment_analysis._validate_analysis(data)


def test_validate_analysis_rejects_non_string_list_items():
    data = {
        "summary": "Judgment summary.",
        "legal_issues": ["Valid issue", 123],
        "parties_arguments": [],
        "court_reasoning": "",
        "holding": "",
        "legal_principles": [],
        "relevant_paragraphs": [],
    }

    with pytest.raises(CaseAnalysisError, match="Invalid list item"):
        judgment_analysis._validate_analysis(data)


def test_validate_analysis_normalizes_valid_list_items():
    data = {
        "summary": "Judgment summary.",
        "legal_issues": ["  Maintainability  "],
        "parties_arguments": [],
        "court_reasoning": "",
        "holding": "",
        "legal_principles": [],
        "relevant_paragraphs": [],
    }

    result = judgment_analysis._validate_analysis(data)

    assert result["legal_issues"] == '["Maintainability"]'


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
        lambda prompt, **kwargs: json.dumps(expected),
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
        lambda prompt, **kwargs: json.dumps(response),
    )

    with pytest.raises(CaseAnalysisError):
        judgment_analysis.analyze_judgment(
            judgment_text="This is a sample judgment. " * 20,
            court="Islamabad High Court",
        )


def test_analyze_judgment_handles_ai_failure(monkeypatch):
    def fail_call(prompt, **kwargs):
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
import json


def test_split_judgment_prefers_actual_newline_boundary():
    original = ("A" * 60) + "\n" + ("B" * 60)

    chunks = judgment_analysis._split_judgment_into_chunks(
        original,
        chunk_size=80,
    )

    assert len(chunks) == 2
    assert chunks[0].endswith("\n")
    assert "".join(chunks) == original


def test_split_judgment_preserves_all_text():
    original = ("Paragraph one. " * 1500) + ("Paragraph two. " * 1500)

    chunks = judgment_analysis._split_judgment_into_chunks(
        original,
        chunk_size=20000,
    )

    assert len(chunks) > 1
    assert "".join(chunks) == original
    assert all(chunks)


def test_long_judgment_analyzes_chunks_and_consolidates(monkeypatch):
    calls = []

    def fake_groq(prompt, **kwargs):
        calls.append(prompt)
        return json.dumps({
            "summary": "Chunk or consolidated summary.",
            "legal_issues": ["Maintainability"],
            "parties_arguments": [],
            "court_reasoning": "Court reasoning.",
            "holding": "Petition decided.",
            "legal_principles": [],
            "relevant_paragraphs": [],
        })

    monkeypatch.setattr(judgment_analysis, "_call_groq", fake_groq)

    original = "This is a judgment paragraph. " * 1800

    result = judgment_analysis.analyze_judgment(
        judgment_text=original,
        court="Sindh High Court",
    )

    expected_chunks = len(
        judgment_analysis._split_judgment_into_chunks(original)
    )

    assert expected_chunks > 1
    assert len(calls) == expected_chunks + 1
    assert result["summary"] == "Chunk or consolidated summary."
    assert result["legal_issues"] == '["Maintainability"]'


def test_long_judgment_stops_if_chunk_analysis_fails(monkeypatch):
    calls = []

    def fake_groq(prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 2:
            raise CaseAnalysisError("Simulated chunk failure")
        return json.dumps({
            "summary": "Chunk summary.",
            "legal_issues": [],
            "parties_arguments": [],
            "court_reasoning": "",
            "holding": "",
            "legal_principles": [],
            "relevant_paragraphs": [],
        })

    monkeypatch.setattr(judgment_analysis, "_call_groq", fake_groq)

    original = "This is a judgment paragraph. " * 1800

    with pytest.raises(CaseAnalysisError, match="Simulated chunk failure"):
        judgment_analysis.analyze_judgment(
            judgment_text=original,
            court="Sindh High Court",
        )

def test_analyze_judgment_accepts_exact_maximum_size(monkeypatch):
    response = {
        "summary": "Maximum-size judgment summary.",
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
        lambda prompt, **kwargs: json.dumps(response),
    )

    result = judgment_analysis.analyze_judgment(
        judgment_text="A" * judgment_analysis.MAX_JUDGMENT_CHARS,
        court="Supreme Court of Pakistan",
    )

    assert result["summary"] == "Maximum-size judgment summary."
