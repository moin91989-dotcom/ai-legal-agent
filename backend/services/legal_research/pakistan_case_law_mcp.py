import json
import os
from typing import Any

import httpx


MCP_URL = os.getenv(
    "PAKISTAN_CASE_LAW_MCP_URL",
    "https://pakistancaselaw.com/mcp",
)

TIMEOUT = httpx.Timeout(45.0, connect=15.0)


class PakistanCaseLawMCPError(Exception):
    """Raised when the Pakistan Case Law MCP request fails."""


def _parse_sse_response(response: httpx.Response) -> dict:
    response.raise_for_status()

    for line in response.text.splitlines():
        if not line.startswith("data: "):
            continue

        try:
            payload = json.loads(line[6:])
        except json.JSONDecodeError:
            continue

        if payload.get("error"):
            raise PakistanCaseLawMCPError(
                str(payload["error"])[:1000]
            )

        return payload

    raise PakistanCaseLawMCPError(
        "MCP server returned no valid JSON-RPC response."
    )


def _extract_tool_result(payload: dict) -> Any:
    result = payload.get("result", {})

    if result.get("isError"):
        content = result.get("content", [])
        message = "MCP tool returned an error."

        if content and content[0].get("text"):
            message = content[0]["text"]

        raise PakistanCaseLawMCPError(message[:2000])

    structured = result.get("structuredContent", {})
    value = structured.get("result")

    if value is not None:
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value
        return value

    content = result.get("content", [])

    for item in content:
        if item.get("type") == "text":
            text = item.get("text", "")

            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text

    return result


def call_mcp_tool(
    tool_name: str,
    arguments: dict,
) -> Any:
    allowed_tools = {
        "caselaw_search",
        "caselaw_search_questions",
        "caselaw_lookup_citation",
        "caselaw_get_case",
        "caselaw_get_citations",
        "caselaw_get_cited_by",
        "caselaw_most_cited",
    }

    if tool_name not in allowed_tools:
        raise ValueError("Unsupported Pakistan Case Law MCP tool.")

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }

    try:
        with httpx.Client(
            timeout=TIMEOUT,
            follow_redirects=False,
        ) as client:
            initialize = client.post(
                MCP_URL,
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {},
                        "clientInfo": {
                            "name": "ai-legal-agent",
                            "version": "1.0",
                        },
                    },
                },
            )

            _parse_sse_response(initialize)

            session_id = initialize.headers.get("mcp-session-id")

            if session_id:
                headers["mcp-session-id"] = session_id

            client.post(
                MCP_URL,
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "method": "notifications/initialized",
                },
            )

            response = client.post(
                MCP_URL,
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": tool_name,
                        "arguments": arguments,
                    },
                },
            )

            payload = _parse_sse_response(response)
            return _extract_tool_result(payload)

    except PakistanCaseLawMCPError:
        raise
    except httpx.HTTPError as exc:
        raise PakistanCaseLawMCPError(
            f"Pakistan Case Law MCP network error: {str(exc)[:500]}"
        ) from exc


def search_cases(
    query: str | None = None,
    court: str | None = None,
    judge: str | None = None,
    author: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    limit: int = 20,
    offset: int = 0,
    sort: str = "relevance",
) -> Any:
    arguments = {
        "query": query,
        "court": court,
        "judge": judge,
        "author": author,
        "year_from": year_from,
        "year_to": year_to,
        "limit": limit,
        "offset": offset,
        "sort": sort,
        "response_format": "json",
    }

    return call_mcp_tool("caselaw_search", arguments)


def search_legal_questions(
    query: str,
    court: str | None = None,
    judge: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> Any:
    return call_mcp_tool(
        "caselaw_search_questions",
        {
            "query": query,
            "court": court,
            "judge": judge,
            "year_from": year_from,
            "year_to": year_to,
            "limit": limit,
            "offset": offset,
            "response_format": "json",
        },
    )


def lookup_citation(
    journal: str,
    year: int | str | None = None,
    page: int | str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> Any:
    return call_mcp_tool(
        "caselaw_lookup_citation",
        {
            "journal": journal,
            "year": year,
            "page": page,
            "limit": limit,
            "offset": offset,
            "response_format": "json",
        },
    )


def get_case(
    case_id: int,
    section: str = "summary",
    paras: int | str | None = None,
    find: str | None = None,
    start: int | str | None = None,
) -> Any:
    return call_mcp_tool(
        "caselaw_get_case",
        {
            "case_id": case_id,
            "section": section,
            "paras": paras,
            "find": find,
            "start": start,
            "response_format": "json",
        },
    )


def get_case_citations(
    case_id: int,
    limit: int = 20,
    offset: int = 0,
) -> Any:
    return call_mcp_tool(
        "caselaw_get_citations",
        {
            "case_id": case_id,
            "limit": limit,
            "offset": offset,
            "response_format": "json",
        },
    )


def get_cases_citing(
    case_id: int,
    limit: int = 20,
    offset: int = 0,
) -> Any:
    return call_mcp_tool(
        "caselaw_get_cited_by",
        {
            "case_id": case_id,
            "limit": limit,
            "offset": offset,
            "response_format": "json",
        },
    )


def get_most_cited_cases(
    limit: int = 20,
    offset: int = 0,
) -> Any:
    return call_mcp_tool(
        "caselaw_most_cited",
        {
            "limit": limit,
            "offset": offset,
            "response_format": "json",
        },
    )
