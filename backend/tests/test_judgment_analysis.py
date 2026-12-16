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


def test_json_analysis_valid_response_uses_one_call(monkeypatch):
    calls = []

    def fake_groq(prompt, **kwargs):
        calls.append(prompt)
        return '{"summary": "Valid response"}'

    monkeypatch.setattr(judgment_analysis, "_call_groq", fake_groq)

    result = judgment_analysis._request_json_analysis(
        "Original prompt",
        max_completion_tokens=1000,
        failure_message="Analysis failed",
    )

    assert result == {"summary": "Valid response"}
    assert len(calls) == 1


def test_json_analysis_repairs_invalid_response_once(monkeypatch):
    calls = []

    def fake_groq(prompt, **kwargs):
        calls.append(prompt)

        if len(calls) == 1:
            return "Invalid JSON response"

        return '{"summary": "Successfully repaired"}'

    monkeypatch.setattr(judgment_analysis, "_call_groq", fake_groq)

    result = judgment_analysis._request_json_analysis(
        "Original prompt",
        max_completion_tokens=1000,
        failure_message="Analysis failed",
    )

    assert result == {"summary": "Successfully repaired"}
    assert len(calls) == 2
    assert "Repair the following AI response" in calls[1]
    assert "Original prompt" not in calls[1]


def test_json_analysis_repair_failure_raises_controlled_error(monkeypatch):
    calls = []

    def fake_groq(prompt, **kwargs):
        calls.append(prompt)
        return "Still invalid JSON"

    monkeypatch.setattr(judgment_analysis, "_call_groq", fake_groq)

    with pytest.raises(
        CaseAnalysisError,
        match="Analysis failed after one JSON repair attempt",
    ):
        judgment_analysis._request_json_analysis(
            "Original prompt",
            max_completion_tokens=1000,
            failure_message="Analysis failed",
        )

    assert len(calls) == 2


def test_json_analysis_repair_input_is_limited_to_last_6000_chars(monkeypatch):
    calls = []
    invalid_response = ("A" * 1000) + ("B" * 6000)

    def fake_groq(prompt, **kwargs):
        calls.append(prompt)

        if len(calls) == 1:
            return invalid_response

        return '{"summary": "Repaired"}'

    monkeypatch.setattr(judgment_analysis, "_call_groq", fake_groq)

    result = judgment_analysis._request_json_analysis(
        "Original prompt",
        max_completion_tokens=1000,
        failure_message="Analysis failed",
    )

    assert result == {"summary": "Repaired"}
    assert len(calls) == 2
    assert ("B" * 6000) in calls[1]
    assert ("A" * 1000) not in calls[1]



def test_json_repair_returns_valid_first_response_without_retry(monkeypatch):
    calls = []
    expected = {"summary": "Valid analysis."}

    def fake_groq(prompt, **kwargs):
        calls.append(prompt)
        return json.dumps(expected)

    monkeypatch.setattr(judgment_analysis, "_call_groq", fake_groq)

    result = judgment_analysis._request_json_analysis(
        "Original prompt",
        max_completion_tokens=1000,
        failure_message="Analysis failed",
    )

    assert result == expected
    assert len(calls) == 1
    assert calls[0] == "Original prompt"


def test_json_repair_retries_once_and_returns_repaired_object(monkeypatch):
    calls = []
    expected = {"summary": "Repaired analysis."}

    def fake_groq(prompt, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            return '{"summary": invalid json'
        return json.dumps(expected)

    monkeypatch.setattr(judgment_analysis, "_call_groq", fake_groq)

    result = judgment_analysis._request_json_analysis(
        "Original prompt",
        max_completion_tokens=1000,
        failure_message="Analysis failed",
    )

    assert result == expected
    assert len(calls) == 2
    assert "INVALID RESPONSE TO REPAIR" in calls[1]
    assert "Do not perform new research" in calls[1]


def test_json_repair_stops_after_one_failed_repair(monkeypatch):
    calls = []

    def fake_groq(prompt, **kwargs):
        calls.append(prompt)
        return "This is not valid JSON."

    monkeypatch.setattr(judgment_analysis, "_call_groq", fake_groq)

    with pytest.raises(
        CaseAnalysisError,
        match="after one JSON repair attempt",
    ):
        judgment_analysis._request_json_analysis(
            "Original prompt",
            max_completion_tokens=1000,
            failure_message="Analysis failed",
        )

    assert len(calls) == 2
