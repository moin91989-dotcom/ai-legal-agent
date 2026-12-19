from services import persistent_case_analysis


def test_canonicalize_chunk_sources_uses_actual_document_filename():
    result = {
        "summary": "Case summary",
        "parties": [{"name": "Petitioner", "source_document": "Wrong heading"}],
        "facts": [{"fact_text": "A fact", "source_document": None}],
        "events": [{"event_description": "Notice issued", "source_document": "DOCUMENT 07"}],
        "claims": [{"claim_text": "A claim", "source_document": "Other heading"}],
    }

    normalized = persistent_case_analysis._canonicalize_chunk_sources(
        result,
        "Crescent_Case_File.docx",
    )

    for key in ("parties", "facts", "events", "claims"):
        assert normalized[key][0]["source_document"] == "Crescent_Case_File.docx"


def test_canonicalize_chunk_sources_does_not_mutate_original_result():
    result = {
        "summary": "Case summary",
        "parties": [],
        "facts": [],
        "events": [{"event_description": "Notice issued", "source_document": None}],
        "claims": [],
    }

    persistent_case_analysis._canonicalize_chunk_sources(
        result,
        "Crescent_Case_File.docx",
    )

    assert result["events"][0]["source_document"] is None


def test_merge_chunk_results_removes_normalized_duplicate_events():
    first = {
        "summary": "First chunk",
        "parties": [],
        "facts": [],
        "events": [{
            "event_date": "2024-07-15",
            "event_description": "Show-cause notice issued",
            "source_document": "case.docx",
            "source_snippet": "Notice issued",
            "page_number": 4,
            "confidence": 0.9,
        }],
        "claims": [],
    }
    duplicate = {
        "summary": "Second chunk",
        "parties": [],
        "facts": [],
        "events": [{
            "event_date": "2024-07-15",
            "event_description": "  SHOW-CAUSE NOTICE ISSUED  ",
            "source_document": "case.docx",
            "source_snippet": "A slightly different snippet",
            "page_number": 4,
            "confidence": 0.8,
        }],
        "claims": [],
    }

    merged = persistent_case_analysis._merge_chunk_results([first, duplicate])

    assert len(merged["events"]) == 1


def test_merge_chunk_results_preserves_different_events_on_same_date():
    first = {
        "summary": "First chunk",
        "parties": [],
        "facts": [],
        "events": [{
            "event_date": "2024-07-15",
            "event_description": "Show-cause notice issued",
            "source_document": "case.docx",
            "source_snippet": "Notice issued",
            "page_number": 4,
            "confidence": 0.9,
        }],
        "claims": [],
    }
    second = {
        "summary": "Second chunk",
        "parties": [],
        "facts": [],
        "events": [{
            "event_date": "2024-07-15",
            "event_description": "Notice delivered through portal",
            "source_document": "case.docx",
            "source_snippet": "Portal delivery record",
            "page_number": 4,
            "confidence": 0.9,
        }],
        "claims": [],
    }

    merged = persistent_case_analysis._merge_chunk_results([first, second])

    assert len(merged["events"]) == 2
