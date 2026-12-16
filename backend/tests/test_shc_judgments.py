import pytest

from services.legal_research.shc_judgments import (
    SHCSearchError,
    parse_shc_judgment_listing,
    _is_official_shc_url,
)


def test_parse_shc_judgment_record():
    html = """
    <table>
      <tr>
        <td>1682/2009</td>
        <td>
          <a href="view-file/MTM1NzE3Y2Ztcy1kYzgz">
            Suit MAZHAR SAYEED V/S ATIF MAZHAR
          </a>
        </td>
      </tr>
    </table>
    """

    records = parse_shc_judgment_listing(html)

    assert len(records) == 1
    assert records[0].case_number == "1682/2009"
    assert "MAZHAR SAYEED" in records[0].title
    assert records[0].court == "Sindh High Court"
    assert records[0].verification_status == "unverified"
    assert records[0].source_url.startswith(
        "https://caselaw.shc.gov.pk/caselaw/view-file/"
    )


def test_duplicate_document_urls_are_removed():
    html = """
    <table>
      <tr><td>1/2020</td><td><a href="view-file/abc">Case One</a></td></tr>
      <tr><td>2/2021</td><td><a href="view-file/abc">Case Two</a></td></tr>
    </table>
    """

    records = parse_shc_judgment_listing(html)

    assert len(records) == 1


def test_external_document_url_is_rejected():
    html = """
    <table>
      <tr><td><a href="https://example.com/view-file/abc">Fake</a></td></tr>
    </table>
    """

    assert parse_shc_judgment_listing(html) == []


def test_empty_listing_raises_error():
    with pytest.raises(SHCSearchError):
        parse_shc_judgment_listing("")


def test_only_official_https_host_is_allowed():
    assert _is_official_shc_url(
        "https://caselaw.shc.gov.pk/caselaw/view-file/abc"
    )
    assert not _is_official_shc_url(
        "http://caselaw.shc.gov.pk/caselaw/view-file/abc"
    )
    assert not _is_official_shc_url(
        "https://example.com/view-file/abc"
    )

def test_save_shc_records_skips_existing_urls():
    from services.legal_research.shc_judgments import (
        SHCJudgmentRecord,
        save_shc_judgment_records,
    )

    class FakeQuery:
        def filter(self, condition):
            self.condition = condition
            return self

        def first(self):
            return None

    class FakeSession:
        def __init__(self):
            self.added = []
            self.committed = False

        def query(self, model):
            return FakeQuery()

        def add(self, item):
            self.added.append(item)

        def commit(self):
            self.committed = True

        def rollback(self):
            pass

        def close(self):
            pass

    fake_session = FakeSession()

    record = SHCJudgmentRecord(
        case_number="1682/2009",
        title="Test judgment",
        court="Sindh High Court",
        source_url="https://caselaw.shc.gov.pk/caselaw/view-file/test",
    )

    inserted = save_shc_judgment_records(
        [record],
        session_factory=lambda: fake_session,
    )

    assert inserted == 1
    assert len(fake_session.added) == 1
    assert fake_session.added[0].verification_status == "unverified"
    assert fake_session.committed


