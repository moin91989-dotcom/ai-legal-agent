import json

from services import case_analysis
from services.legal_research import issue_identification


def test_case_analysis_chunks_preserve_all_text():
    text = ("Pakistani tax litigation facts.\n" * 500)
    chunks = case_analysis._split_case_text_into_chunks(text, chunk_size=500)

    assert len(chunks) > 1
    assert "".join(chunks) == text
    assert all(len(chunk) <= 500 for chunk in chunks)


def test_issue_context_chunks_preserve_all_text():
    text = ("Legal issue identification material.\n" * 500)
    chunks = issue_identification._split_issue_context_into_chunks(
        text, chunk_size=500
    )

    assert len(chunks) > 1
    assert "".join(chunks) == text
    assert all(len(chunk) <= 500 for chunk in chunks)


def test_issue_identification_removes_duplicate_questions(monkeypatch):
    context = "A" * 2500
    calls = []

    first_response = {
        "issues": [{
            "title": "Right to fair hearing",
            "issue_question": "Was the right to fair hearing violated?",
            "description": "The supplied facts indicate no hearing.",
            "category": "Constitutional",
            "priority": 1,
            "confidence": 0.9,
        }]
    }

    second_response = {
        "issues": [
            {
                "title": "Fair hearing violation",
                "issue_question": "Was the right to fair hearing violated?",
                "description": "The supplied facts indicate no hearing.",
                "category": "Constitutional",
                "priority": 1,
                "confidence": 0.9,
            },
            {
                "title": "Unlawful attachment",
                "issue_question": "Was the bank account attachment lawful?",
                "description": "The supplied facts describe an attachment.",
                "category": "Tax",
                "priority": 2,
                "confidence": 0.8,
            },
        ]
    }

    responses = [first_response, second_response]

    def fake_call_groq(prompt):
        calls.append(prompt)
        return json.dumps(responses[len(calls) - 1])

    monkeypatch.setattr(
        issue_identification, "_call_groq", fake_call_groq
    )

    result = issue_identification.identify_legal_issues(context)

    assert len(calls) == 2
    assert len(result) == 2
    assert result[0]["issue_question"] == (
        "Was the right to fair hearing violated?"
    )
    assert result[1]["issue_question"] == (
        "Was the bank account attachment lawful?"
    )



def test_case_analysis_validators_accept_normalized_results():
    raw_party = {
        "name": "M/s Crescent Industrial Technologies",
        "role": "Petitioner",
    }
    raw_fact = {"fact": "The return was filed on 31 October 2023."}
    raw_event = {
        "event": "Show-cause notice issued",
        "date": "2024-07-15",
    }
    raw_claim = {
        "claim": "The assessment order is unlawful.",
        "type": "Constitutional",
    }

    validators = [
        (case_analysis._validate_party, raw_party),
        (case_analysis._validate_fact, raw_fact),
        (case_analysis._validate_event, raw_event),
        (case_analysis._validate_claim, raw_claim),
    ]

    for validator, raw_value in validators:
        normalized = validator(raw_value)
        validated_again = validator(normalized)
        assert validated_again == normalized


def test_groq_daily_quota_error_stops_retries(monkeypatch):
    from types import SimpleNamespace

    calls = []

    class FakeRateLimitError(Exception):
        status_code = 429

    def fake_create(**kwargs):
        calls.append(kwargs)
        raise FakeRateLimitError(
            "Error 429: tokens per day (TPD) limit exceeded"
        )

    fake_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                with_raw_response=SimpleNamespace(
                    create=fake_create
                )
            )
        )
    )

    monkeypatch.setattr(
        case_analysis, "Groq", lambda api_key: fake_client
    )
    monkeypatch.setattr(
        case_analysis, "_wait_for_groq_budget", lambda prompt: None
    )
    monkeypatch.setattr(
        case_analysis, "_update_groq_budget", lambda headers: None
    )
    monkeypatch.setattr(
        case_analysis.os, "getenv", lambda key: "test-api-key"
    )

    try:
        case_analysis._call_groq("test prompt")
        assert False, "Expected daily quota error"
    except case_analysis.CaseAnalysisError as exc:
        assert "daily token quota exhausted" in str(exc).lower()

    assert len(calls) == 1

def test_groq_daily_usage_is_saved_and_reloaded(tmp_path, monkeypatch):
    usage_file = tmp_path / "groq_usage.json"
    monkeypatch.setattr(case_analysis, "GROQ_USAGE_FILE", usage_file)

    case_analysis._record_groq_usage(1250)

    events, total = case_analysis._get_recent_groq_usage()

    assert usage_file.exists()
    assert len(events) == 1
    assert total == 1250


def test_groq_daily_usage_expires_after_24_hours(tmp_path, monkeypatch):
    import time

    usage_file = tmp_path / "groq_usage.json"
    monkeypatch.setattr(case_analysis, "GROQ_USAGE_FILE", usage_file)

    now = time.time()
    usage_file.write_text(
        json.dumps({
            "events": [
                {"timestamp": now - (25 * 60 * 60), "tokens": 5000},
                {"timestamp": now - 60, "tokens": 1000},
            ]
        }),
        encoding="utf-8",
    )

    events, total = case_analysis._get_recent_groq_usage(now)

    assert len(events) == 1
    assert total == 1000


def test_groq_daily_budget_blocks_excess_usage(tmp_path, monkeypatch):
    usage_file = tmp_path / "groq_usage.json"
    monkeypatch.setattr(case_analysis, "GROQ_USAGE_FILE", usage_file)
    monkeypatch.setattr(case_analysis, "GROQ_DAILY_APP_BUDGET", 100)
    monkeypatch.setattr(case_analysis, "GROQ_MAX_COMPLETION_TOKENS", 10)

    case_analysis._record_groq_usage(95)

    try:
        case_analysis._check_groq_daily_budget("test")
        assert False, "Expected daily budget protection"
    except case_analysis.CaseAnalysisError as exc:
        assert "budget" in str(exc).lower()


def test_groq_daily_budget_fails_closed_on_corrupt_file(tmp_path, monkeypatch):
    usage_file = tmp_path / "groq_usage.json"
    usage_file.write_text("{invalid json", encoding="utf-8")
    monkeypatch.setattr(case_analysis, "GROQ_USAGE_FILE", usage_file)

    try:
        case_analysis._check_groq_daily_budget("test")
        assert False, "Expected corrupt usage file error"
    except case_analysis.CaseAnalysisError as exc:
        assert "usage tracking" in str(exc).lower()


def test_groq_api_response_records_actual_token_usage(tmp_path, monkeypatch):
    from types import SimpleNamespace

    usage_file = tmp_path / "groq_usage.json"
    monkeypatch.setattr(case_analysis, "GROQ_USAGE_FILE", usage_file)
    monkeypatch.setattr(
        case_analysis, "_check_groq_daily_budget", lambda prompt: None
    )
    monkeypatch.setattr(
        case_analysis, "_wait_for_groq_budget", lambda prompt: None
    )
    monkeypatch.setattr(
        case_analysis, "_update_groq_budget", lambda headers: None
    )
    monkeypatch.setattr(
        case_analysis.os, "getenv", lambda key: "test-api-key"
    )

    response = SimpleNamespace(
        usage=SimpleNamespace(total_tokens=875),
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content='{"summary":"Test"}')
            )
        ],
    )
    raw_response = SimpleNamespace(
        headers={},
        parse=lambda: response,
    )
    fake_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                with_raw_response=SimpleNamespace(
                    create=lambda **kwargs: raw_response
                )
            )
        )
    )
    monkeypatch.setattr(
        case_analysis, "Groq", lambda api_key: fake_client
    )

    result = case_analysis._call_groq("test prompt")

    events, total = case_analysis._get_recent_groq_usage()

    assert result == '{"summary":"Test"}'
    assert len(events) == 1
    assert total == 875
