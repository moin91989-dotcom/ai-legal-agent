import pytest
from datetime import date

from services.legal_research.lhc_judgments import (
    LHCSearchError,
    parse_lhc_judgment_listing,
    _is_official_lhc_url,
)


def sample_lhc_html():
    return """
    <table>
      <tr>
        <td>1</td>
        <td>Civil Revision<br/>1594-25</td>
        <td>MUHAMMAD ASIF VS MUHAMMAD ARSHAD ETC</td>
        <td>Mr. Justice Muzamil Akhtar Shabir</td>
        <td>26-12-2025</td>
        <td>2025 LHC 8083</td>
        <td>2026 CLC 1570 [Lahore(Multan Bench)]</td>
        <td><a href="https://sys.lhc.gov.pk/appjudgments/2025LHC8083.pdf">PDF</a></td>
      </tr>
    </table>
    """


def test_parse_lhc_judgment_record():
    records = parse_lhc_judgment_listing(sample_lhc_html())

    assert len(records) == 1
    assert records[0].case_number == "1594-25"
    assert records[0].court == "Lahore High Court"
    assert records[0].citation == "2025 LHC 8083"
    assert records[0].judges == "Mr. Justice Muzamil Akhtar Shabir"
    assert records[0].decision_date == date(2025, 12, 26)
    assert records[0].bench == "Lahore(Multan Bench)"
    assert records[0].source_url.endswith("2025LHC8083.pdf")


def test_duplicate_pdf_urls_are_removed():
    html = sample_lhc_html().replace(
        "</table>",
        """
        <tr>
          <td>2</td>
          <td>Appeal<br/>200-25</td>
          <td>Another Case</td>
          <td>Another Judge</td>
          <td>27-12-2025</td>
          <td>2025 LHC 9000</td>
          <td>Other Citation</td>
          <td><a href="https://sys.lhc.gov.pk/appjudgments/2025LHC8083.pdf">PDF</a></td>
        </tr>
        </table>
        """,
    )

    assert len(parse_lhc_judgment_listing(html)) == 1


def test_external_pdf_url_is_rejected():
    html = sample_lhc_html().replace(
        "https://sys.lhc.gov.pk/appjudgments/2025LHC8083.pdf",
        "https://example.com/fake.pdf",
    )

    assert parse_lhc_judgment_listing(html) == []


def test_empty_listing_raises_error():
    with pytest.raises(LHCSearchError):
        parse_lhc_judgment_listing("")


def test_only_official_https_hosts_are_allowed():
    assert _is_official_lhc_url(
        "https://data.lhc.gov.pk/reported_judgments/"
    )
    assert _is_official_lhc_url(
        "https://sys.lhc.gov.pk/appjudgments/test.pdf",
        document=True,
    )
    assert not _is_official_lhc_url(
        "http://sys.lhc.gov.pk/appjudgments/test.pdf",
        document=True,
    )
    assert not _is_official_lhc_url(
        "https://example.com/test.pdf",
        document=True,
    )
    assert not _is_official_lhc_url(
        "https://sys.lhc.gov.pk.evil.com/test.pdf",
        document=True,
    )




def test_save_lhc_records():
    from services.legal_research.lhc_judgments import (
        LHCJudgmentRecord,
        save_lhc_judgment_records,
    )

    class FakeQuery:
        def filter(self, *conditions):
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

    record = LHCJudgmentRecord(
        case_number="1594-25",
        title="Test LHC judgment",
        court="Lahore High Court",
        source_url="https://sys.lhc.gov.pk/appjudgments/test.pdf",
        citation="2025 LHC 8083",
        judges="Test Judge",
    )

    result = save_lhc_judgment_records(
        [record],
        session_factory=lambda: fake_session,
    )

    assert result["inserted"] == 1
    assert result["skipped"] == 0
    assert len(fake_session.added) == 1
    assert fake_session.added[0].court == "Lahore High Court"
    assert fake_session.added[0].citation == "2025 LHC 8083"
    assert fake_session.added[0].retrieval_status == "pending"
    assert fake_session.added[0].verification_status == "unverified"
    assert fake_session.committed


def test_lhc_downloader_rejects_invalid_batch_limit():
    from services.legal_research.lhc_judgments import (
        download_lhc_judgments_batch,
    )

    for invalid_limit in (0, 26, -1):
        with pytest.raises(ValueError):
            download_lhc_judgments_batch(limit=invalid_limit)


def test_lhc_downloader_rejects_invalid_retry_flag():
    from services.legal_research.lhc_judgments import (
        download_lhc_judgments_batch,
    )

    with pytest.raises(ValueError):
        download_lhc_judgments_batch(retry_failed="yes")


def test_lhc_downloader_processes_pending_judgment(monkeypatch):
    import database
    import services.legal_research.lhc_judgments as lhc

    class FakeRecord:
        id = 9001
        source_url = "https://sys.lhc.gov.pk/appjudgments/test.pdf"
        retrieval_attempts = 0

    record = FakeRecord()

    class FakeQuery:
        def filter(self, *args):
            return self

        def order_by(self, *args):
            return self

        def limit(self, value):
            return self

        def all(self):
            return [record]

        def first(self):
            return record

    class FakeSession:
        def query(self, model):
            return FakeQuery()

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(
        database,
        "SessionLocal",
        lambda: FakeSession(),
    )
    monkeypatch.setattr(
        lhc,
        "fetch_lhc_judgment_document_text",
        lambda url: "A" * 200,
    )
    monkeypatch.setattr(
        lhc,
        "update_lhc_judgment_text",
        lambda url, text: True,
    )

    result = lhc.download_lhc_judgments_batch(limit=1)

    assert result["selected"] == 1
    assert result["downloaded"] == 1
    assert result["failed"] == 0
    assert record.retrieval_attempts == 1


def test_lhc_downloader_records_failed_download(monkeypatch):
    import database
    import services.legal_research.lhc_judgments as lhc

    class FakeRecord:
        id = 9002
        source_url = "https://sys.lhc.gov.pk/appjudgments/fail.pdf"
        retrieval_attempts = 0
        retrieval_status = "pending"
        retrieval_error = None

    record = FakeRecord()

    class FakeQuery:
        def filter(self, *args):
            return self

        def order_by(self, *args):
            return self

        def limit(self, value):
            return self

        def all(self):
            return [record]

        def first(self):
            return record

    class FakeSession:
        def query(self, model):
            return FakeQuery()

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(
        database,
        "SessionLocal",
        lambda: FakeSession(),
    )

    def fail_download(url):
        raise lhc.LHCSearchError("Simulated PDF download failure")

    monkeypatch.setattr(
        lhc,
        "fetch_lhc_judgment_document_text",
        fail_download,
    )

    result = lhc.download_lhc_judgments_batch(limit=1)

    assert result["selected"] == 1
    assert result["downloaded"] == 0
    assert result["failed"] == 1
    assert record.retrieval_attempts == 1
    assert record.retrieval_status == "failed"
    assert "Simulated PDF download failure" in record.retrieval_error
