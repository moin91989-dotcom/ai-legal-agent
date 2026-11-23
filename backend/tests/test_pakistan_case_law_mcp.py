import pytest

from services.legal_research import pakistan_case_law_mcp as mcp


def test_search_cases_sends_filters(monkeypatch):
    captured = {}

    def fake_call(name, arguments):
        captured["name"] = name
        captured["arguments"] = arguments
        return {"total": 1, "items": []}

    monkeypatch.setattr(mcp, "call_mcp_tool", fake_call)

    result = mcp.search_cases(
        query="constitutional rights",
        court="Supreme Court",
        judge="Qazi Faez Isa",
        year_from=2020,
        year_to=2026,
        limit=5,
    )

    assert result["total"] == 1
    assert captured["name"] == "caselaw_search"
    assert captured["arguments"]["court"] == "Supreme Court"
    assert captured["arguments"]["judge"] == "Qazi Faez Isa"
    assert captured["arguments"]["limit"] == 5


def test_search_legal_questions():
    result = {"items": [{"id": 1}]}

    original = mcp.call_mcp_tool
    try:
        mcp.call_mcp_tool = lambda name, args: result
        assert mcp.search_legal_questions("delay in lodging FIR") == result
    finally:
        mcp.call_mcp_tool = original


def test_lookup_citation():
    original = mcp.call_mcp_tool
    captured = {}

    def fake(name, args):
        captured["name"] = name
        captured["args"] = args
        return {"items": []}

    try:
        mcp.call_mcp_tool = fake
        mcp.lookup_citation("SCMR", year=2025, page=100)
    finally:
        mcp.call_mcp_tool = original

    assert captured["name"] == "caselaw_lookup_citation"
    assert captured["args"]["year"] == 2025
    assert captured["args"]["page"] == 100


def test_get_case_full_text():
    original = mcp.call_mcp_tool
    captured = {}

    def fake(name, args):
        captured["name"] = name
        captured["args"] = args
        return {"judgment": "sample"}

    try:
        mcp.call_mcp_tool = fake
        result = mcp.get_case(123, section="full", find="fundamental rights")
    finally:
        mcp.call_mcp_tool = original

    assert result["judgment"] == "sample"
    assert captured["name"] == "caselaw_get_case"
    assert captured["args"]["section"] == "full"
    assert captured["args"]["find"] == "fundamental rights"


def test_citation_graph_tools():
    original = mcp.call_mcp_tool
    calls = []

    def fake(name, args):
        calls.append(name)
        return {"items": []}

    try:
        mcp.call_mcp_tool = fake
        mcp.get_case_citations(10)
        mcp.get_cases_citing(10)
        mcp.get_most_cited_cases()
    finally:
        mcp.call_mcp_tool = original

    assert calls == [
        "caselaw_get_citations",
        "caselaw_get_cited_by",
        "caselaw_most_cited",
    ]


def test_unsupported_tool_rejected():
    with pytest.raises(ValueError):
        mcp.call_mcp_tool("unknown_tool", {})


def test_extract_structured_json_result():
    payload = {
        "result": {
            "structuredContent": {
                "result": '{"total": 3}'
            },
            "isError": False,
        }
    }

    assert mcp._extract_tool_result(payload) == {"total": 3}


def test_mcp_tool_error_raised():
    payload = {
        "result": {
            "isError": True,
            "content": [{"type": "text", "text": "Access denied"}],
        }
    }

    with pytest.raises(mcp.PakistanCaseLawMCPError):
        mcp._extract_tool_result(payload)


def test_sse_parser():
    class FakeResponse:
        text = 'event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{"ok":true}}'

        def raise_for_status(self):
            pass

    assert mcp._parse_sse_response(FakeResponse())["result"]["ok"] is True
