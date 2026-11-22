import pytest

from services.legal_research.phc_judgments import (
    PHCJudgmentError,
    PHCJudgmentRecord,
    parse_phc_judgment_listing,
    _is_official_phc_url,
    save_phc_judgment_records,
    download_phc_judgments_batch,
)


def sample_phc_html():
    return """
    <table id="employee_list">
      <tr>
        <th>S.No</th><th>Case</th><th>Remarks</th>
        <th>Other Citation</th><th>PHC Neutral Citation</th>
        <th>Decision Date</th><th>S.C.Status</th><th>Category</th>
        <th>Judgment</th><th>SC Judgment</th>
      </tr>
      <tr>
        <td>1</td>
        <td>C.R No. 204-P of 2022 Abdul Qayum Khattak Vs Abu-ul-Hassan</td>
        <td>Order XXI rule 99 &amp; 101 CPC</td>
        <td>awaited</td>
        <td>2026 PHC 1</td>
        <td>24-12-2025</td>
        <td></td>
        <td>Civil</td>
        <td><a href="https://peshawarhighcourt.gov.pk/PHCCMS//judgments/test.pdf">PDF</a></td>
        <td></td>
      </tr>
    </table>
    """


def test_parse_phc_judgment_record():
    records = parse_phc_judgment_listing(sample_phc_html())

    assert len(records) == 1
    assert records[0].citation == "2026 PHC 1"
    assert records[0].decision_date == "24-12-2025"
    assert records[0].category == "Civil"
    assert records[0].court == "Peshawar High Court"
    assert records[0].source_url.endswith("test.pdf")


def test_duplicate_phc_pdf_urls_are_removed():
    html = sample_phc_html().replace(
        "</table>",
        """
        <tr>
          <td>2</td><td>Another Case</td><td>Remarks</td>
          <td></td><td>2026 PHC 2</td><td>25-12-2025</td>
          <td></td><td>Civil</td>
          <td><a href="https://peshawarhighcourt.gov.pk/PHCCMS//judgments/test.pdf">PDF</a></td>
          <td></td>
        </tr></table>
        """,
    )
    assert len(parse_phc_judgment_listing(html)) == 1


def test_external_phc_pdf_is_rejected():
    html = sample_phc_html().replace(
        "https://peshawarhighcourt.gov.pk/PHCCMS//judgments/test.pdf",
        "https://example.com/fake.pdf",
    )
    assert parse_phc_judgment_listing(html) == []


def test_empty_phc_listing_raises_error():
    with pytest.raises(PHCJudgmentError):
        parse_phc_judgment_listing("")


def test_phc_url_security():
    assert _is_official_phc_url(
        "https://peshawarhighcourt.gov.pk/PHCCMS//judgments/test.pdf",
        pdf=True,
    )
    assert _is_official_phc_url(
        "https://peshawarhighcourt.gov.pk/PHCCMS/judgments/test.pdf",
        pdf=True,
    )
    assert not _is_official_phc_url(
        "http://peshawarhighcourt.gov.pk/PHCCMS/judgments/test.pdf",
        pdf=True,
    )
    assert not _is_official_phc_url(
        "https://example.com/PHCCMS/judgments/test.pdf",
        pdf=True,
    )


def test_save_phc_records():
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
    record = PHCJudgmentRecord(
        case_number="C.R No. 204-P of 2022",
        title="Test PHC judgment",
        remarks="Test remarks",
        citation="2026 PHC 1",
        other_citation="awaited",
        decision_date="24-12-2025",
        category="Civil",
        source_url="https://peshawarhighcourt.gov.pk/PHCCMS//judgments/test.pdf",
    )

    result = save_phc_judgment_records(
        [record],
        session_factory=lambda: fake_session,
    )

    assert result["inserted"] == 1
    assert result["skipped"] == 0
    assert fake_session.added[0].court == "Peshawar High Court"
    assert fake_session.added[0].citation == "2026 PHC 1"
    assert fake_session.added[0].decision_date.isoformat() == "2025-12-24"
    assert fake_session.added[0].retrieval_status == "pending"
    assert fake_session.added[0].verification_status == "unverified"
    assert fake_session.committed


def test_phc_downloader_rejects_invalid_batch_limits():
    for limit in (0, 26, -1):
        with pytest.raises(ValueError):
            download_phc_judgments_batch(limit=limit)


def test_phc_downloader_rejects_invalid_retry_flag():
    with pytest.raises(ValueError):
        download_phc_judgments_batch(retry_failed="yes")
