import pytest

from services.legal_research.supreme_court_judgments import (
    SCJudgmentError,
    _is_official_sc_url,
    parse_sc_judgment_listing,
)


def test_accepts_official_supreme_court_pdf():
    assert _is_official_sc_url(
        "https://www.scp.gov.pk/Judgments/c.p._82_l_2026.pdf",
        pdf=True,
    )


@pytest.mark.parametrize("url", [
    "http://www.scp.gov.pk/Judgments/test.pdf",
    "https://evil.example/Judgments/test.pdf",
    "https://www.scp.gov.pk.evil.example/Judgments/test.pdf",
    "https://www.scp.gov.pk/other/test.pdf",
])
def test_rejects_untrusted_pdf_urls(url):
    assert not _is_official_sc_url(url, pdf=True)


def test_rejects_empty_listing():
    with pytest.raises(SCJudgmentError):
        parse_sc_judgment_listing("")


def test_parses_latest_judgment_listing():
    html = """
    <html><body>
    <table>
      <tr>
        <th>Sr. No.</th><th>Case Subject</th><th>Case No.</th>
        <th>Case Title</th><th>Author Judge</th>
        <th>Judgment Date</th><th>Upload Date</th>
        <th>Citation</th><th>SC Citation</th><th>Download</th>
      </tr>
      <tr>
        <td>1</td><td>Irrigation matter</td><td>C.P.L.A.82-L/2026</td>
        <td>Secretary Irrigation v. Hamza Mukhtar</td>
        <td>Justice Muhammad Ali Mazhar</td>
        <td>01-07-2026</td><td>21-11-2026</td>
        <td>ABC</td><td>SC 2026</td>
        <td><a href="https://www.scp.gov.pk/Judgments/c.p._82_l_2026.pdf">PDF</a></td>
      </tr>
    </table>
    </body></html>
    """

    records = parse_sc_judgment_listing(html)

    assert len(records) == 1
    assert records[0].case_number == "C.P.L.A.82-L/2026"
    assert records[0].judges == "Justice Muhammad Ali Mazhar"
    assert records[0].decision_date == "01-07-2026"


def test_rejects_listing_without_judgment_table():
    with pytest.raises(SCJudgmentError):
        parse_sc_judgment_listing("<html><body>No records</body></html>")
