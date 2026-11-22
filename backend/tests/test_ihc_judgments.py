import pytest
from datetime import date

from services.legal_research.ihc_judgments import (
    IHCJudgmentRecord,
    IHCSearchError,
    _is_official_ihc_url,
    _parse_ihc_date,
    parse_ihc_judgment_listing,
)


def test_parse_ihc_listing():
    payload = [{
        "CASENO": "Writ Petition-123-2026",
        "PARTIES": "A VS Federation of Pakistan",
        "BENCHNAME": "Justice Example",
        "O_CITATION": "2026 CLC 100",
        "DDATE": "14-JAN-2026",
        "ATTACHMENTS": (
            "/attachments/judgements/123/1/judgment.pdf"
        ),
    }]

    records = parse_ihc_judgment_listing(payload)

    assert len(records) == 1
    assert records[0].case_number == "Writ Petition-123-2026"
    assert records[0].citation == "2026 CLC 100"
    assert records[0].decision_date == date(2026, 1, 14)
    assert records[0].court == "Islamabad High Court"
    assert records[0].source_url.endswith("/judgment.pdf")


def test_parse_ihc_asxm_response():
    payload = {
        "d": '[{"CASENO":"WP-1","PARTIES":"A VS B",'
        '"ATTACHMENTS":"/attachments/judgements/1/1/a.pdf"}]'
    }

    records = parse_ihc_judgment_listing(payload)

    assert len(records) == 1
    assert records[0].case_number == "WP-1"


def test_parse_ihc_empty_listing():
    assert parse_ihc_judgment_listing([]) == []
    assert parse_ihc_judgment_listing('"empty"') == []


def test_parse_ihc_rejects_external_attachment():
    payload = [{
        "CASENO": "WP-1",
        "PARTIES": "A VS B",
        "ATTACHMENTS": "https://evil.example/judgment.pdf",
    }]

    with pytest.raises(IHCSearchError):
        parse_ihc_judgment_listing(payload)


def test_ihc_official_url_validation():
    assert _is_official_ihc_url(
        "https://mis.ihc.gov.pk/attachments/judgements/a.pdf"
    )
    assert not _is_official_ihc_url(
        "http://mis.ihc.gov.pk/judgment.pdf"
    )
    assert not _is_official_ihc_url(
        "https://evil.example/judgment.pdf"
    )
    assert not _is_official_ihc_url(
        "https://mis.ihc.gov.pk.evil.example/judgment.pdf"
    )


def test_ihc_date_parser():
    assert _parse_ihc_date("28-OCT-2025") == date(2025, 10, 28)
    assert _parse_ihc_date("invalid") is None
