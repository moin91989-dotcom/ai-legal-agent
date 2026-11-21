from services.legal_research.source_registry import identify_legal_source


def test_identifies_pakistan_code():
    source = identify_legal_source(
        "https://pakistancode.gov.pk/english/"
    )

    assert source is not None
    assert source.name == "Pakistan Code"
    assert source.jurisdiction == "Pakistan"


def test_identifies_pakistan_code_subdomain():
    source = identify_legal_source(
        "https://www.pakistancode.gov.pk/"
    )

    assert source is not None


def test_rejects_untrusted_domain():
    assert identify_legal_source(
        "https://example.com/pakistancode.gov.pk"
    ) is None


def test_rejects_http_url():
    assert identify_legal_source(
        "http://pakistancode.gov.pk/"
    ) is None


def test_rejects_empty_url():
    assert identify_legal_source("") is None


def test_rejects_invalid_url():
    assert identify_legal_source("not-a-url") is None
