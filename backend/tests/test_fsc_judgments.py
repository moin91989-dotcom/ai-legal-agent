import pytest

from services.legal_research.fsc_judgments import (
    FSCJudgmentError,
    _is_official_fsc_url,
    _is_official_document_url,
    parse_fsc_shariat_listing,
    parse_fsc_criminal_response,
)


def test_parse_shariat_listing():
    html = """
    <table>
      <tr>
        <th>#</th><th>Sh.P. / Ref. No</th><th>Party Names</th>
        <th>FSC Citation</th><th>Decision Date</th><th>Author Judge</th>
        <th>Law Challenged</th><th>Remarks</th><th>Judgment</th>
      </tr>
      <tr>
        <td>1</td><td>Sh.P.NO.10/I of 2023</td>
        <td>Party A Vs Federation</td><td>PLD 2025 FSC 1</td>
        <td>19 Mar 2025</td><td>Justice Test Judge</td>
        <td>Custom law</td><td>Partially Allowed</td>
        <td><a href="?view=128">View</a></td>
      </tr>
    </table>
    """
    records = parse_fsc_shariat_listing(html)
    assert len(records) == 1
    assert records[0].case_number == "Sh.P.NO.10/I of 2023"
    assert records[0].citation == "PLD 2025 FSC 1"
    assert records[0].source_url.endswith("?view=128")
    assert records[0].judges == "Justice Test Judge"


def test_shariat_download_link_converted_to_view_url():
    html = """
    <table>
      <tr><th>#</th><th>Sh.P. / Ref. No</th><th>Party</th><th>Citation</th>
      <th>Date</th><th>Judge</th><th>Law</th><th>Remarks</th><th>Judgment</th></tr>
      <tr><td>1</td><td>Sh.P. 1/2024</td><td>Party A</td><td>PLD 2024 FSC 1</td>
      <td>01 Jan 2024</td><td>Judge A</td><td>Law A</td><td>Allowed</td>
      <td><a href="?download=210">Download</a></td></tr>
    </table>
    """
    records = parse_fsc_shariat_listing(html)
    assert records[0].source_url.endswith("?view=210")


def test_shariat_parser_rejects_empty_html():
    with pytest.raises(FSCJudgmentError):
        parse_fsc_shariat_listing("")


def test_shariat_parser_rejects_missing_table():
    with pytest.raises(FSCJudgmentError):
        parse_fsc_shariat_listing("<html><body>No table</body></html>")


def test_shariat_parser_rejects_invalid_id():
    html = """
    <table>
      <tr><th>#</th><th>Sh.P. / Ref. No</th><th>Party</th><th>Citation</th>
      <th>Date</th><th>Judge</th><th>Law</th><th>Remarks</th><th>Judgment</th></tr>
      <tr><td>1</td><td>Party</td><td>Citation</td><td>Date</td>
      <td>Judge</td><td>Law</td><td>Remarks</td>
      <td><a href="?view=abc">View</a></td></tr>
    </table>
    """
    with pytest.raises(FSCJudgmentError):
        parse_fsc_shariat_listing(html)


def test_parse_criminal_response():
    data = {
        "rows": [{
            "casejno": "Criminal Appeal No.01/K OF 2022",
            "pn": "Azmat Khan VERSUS The State",
            "subject": None,
            "decidedby": "Justice A\nJustice B",
            "doj": "31-3-2026",
            "sent": "Section 17(4)",
            "citation": "",
            "yearj": 2026,
            "judgement": "Judgments/Criminal Appeal 01-K.pdf",
        }]
    }
    records = parse_fsc_criminal_response(data)
    assert len(records) == 1
    assert records[0].case_number.startswith("Criminal Appeal")
    assert records[0].title == "Azmat Khan VERSUS The State"
    assert records[0].judges == "Justice A Justice B"
    assert records[0].source_url.endswith("/Judgments/Criminal%20Appeal%2001-K.pdf") or \
           records[0].source_url.endswith("/Judgments/Criminal Appeal 01-K.pdf")


def test_criminal_parser_accepts_json_string():
    records = parse_fsc_criminal_response('{"rows": []}')
    assert records == []


def test_criminal_parser_rejects_invalid_json():
    with pytest.raises(FSCJudgmentError):
        parse_fsc_criminal_response("not-json")


def test_criminal_parser_rejects_wrong_shape():
    with pytest.raises(FSCJudgmentError):
        parse_fsc_criminal_response({"items": []})


def test_criminal_parser_rejects_external_pdf():
    data = {
        "rows": [{
            "casejno": "Case 1",
            "pn": "Party A",
            "judgement": "https://evil.example/file.pdf",
        }]
    }
    assert parse_fsc_criminal_response(data) == []


def test_official_url_validation():
    assert _is_official_fsc_url(
        "https://www.federalshariatcourt.gov.pk/judgments_api.php"
    )
    assert _is_official_fsc_url(
        "https://www.federalshariatcourt.gov.pk/shariatjudgment2.2.php?view=128",
        "shariat",
    )
    assert not _is_official_fsc_url(
        "https://evil.example/shariatjudgment2.2.php?view=128",
        "shariat",
    )
    assert not _is_official_fsc_url(
        "http://www.federalshariatcourt.gov.pk/judgments_api.php"
    )


def test_document_url_validation():
    assert _is_official_document_url(
        "https://www.federalshariatcourt.gov.pk/shariatjudgment2.2.php?view=128"
    )
    assert _is_official_document_url(
        "https://www.federalshariatcourt.gov.pk/Judgments/sample.pdf"
    )
    assert not _is_official_document_url(
        "https://evil.example/Judgments/sample.pdf"
    )
    assert not _is_official_document_url(
        "https://www.federalshariatcourt.gov.pk/Judgments/../evil.pdf"
    )
