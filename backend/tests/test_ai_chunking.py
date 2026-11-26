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
