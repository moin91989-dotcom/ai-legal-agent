import httpx
import pytest
from types import SimpleNamespace

from services.legal_research import pakistan_code
from services.legal_research.pakistan_code import (
    PakistanCodeSearchError,
    search_pakistan_code,
    _extract_search_results,
    _normalize_official_url,
)




def make_panel(url, title, description="Legislation details"):
    return f"""
    <div class="panel panel-warning">
        <div class="panel-heading">
            <a href="{url}">{title}</a>
        </div>
        <div class="panel-body">{description}</div>
    </div>
    """


def test_extract_official_search_results():
    html = f"""
    <html><body><div id="results">
        {make_panel("http://pakistancode.gov.pk/english/act-123", "Constitution of Pakistan", "Constitution and fundamental rights")}
    </div></body></html>
    """

    results = _extract_search_results(html)

    assert len(results) == 1
    assert results[0]["title"] == "Constitution of Pakistan"
    assert results[0]["source_name"] == "Pakistan Code"
    assert results[0]["jurisdiction"] == "Pakistan"
    assert results[0]["verification_status"] == "unverified"
    assert results[0]["source_url"].startswith("https://")


def test_reject_external_domain():
    result = _normalize_official_url(
        "https://example.com/english/act-123"
    )

    assert result is None


def test_reject_non_english_path():
    result = _normalize_official_url(
        "https://pakistancode.gov.pk/other/act-123"
    )

    assert result is None


def test_duplicate_links_are_removed():
    html = f"""
    <html><body><div id="results">
        {make_panel("/english/act-123", "Constitution Act")}
        {make_panel("/english/act-123", "Constitution Act Duplicate")}
    </div></body></html>
    """

    results = _extract_search_results(html)

    assert len(results) == 1


def test_max_results_limit():
    html = f"""
    <html><body><div id="results">
        {make_panel("/english/act-1", "First legislation")}
        {make_panel("/english/act-2", "Second legislation")}
        {make_panel("/english/act-3", "Third legislation")}
    </div></body></html>
    """

    results = _extract_search_results(html, max_results=2)

    assert len(results) == 2


def test_empty_query_raises_error():
    with pytest.raises(PakistanCodeSearchError):
        search_pakistan_code("  ")


def test_invalid_search_type_raises_error():
    with pytest.raises(PakistanCodeSearchError):
        search_pakistan_code("fundamental rights", "invalid")


def test_invalid_max_results_raises_error():
    with pytest.raises(PakistanCodeSearchError):
        search_pakistan_code("fundamental rights", max_results=0)


def test_search_uses_official_portal(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)

        return SimpleNamespace(
            url="https://www.pakistancode.gov.pk/english/sHyuRsF",
            headers={"content-type": "text/html; charset=UTF-8"},
            content=b"<html></html>",
            text=f"""
                <html><body><div id="results">
                    {make_panel("/english/act-123", "Constitution of Pakistan")}
                </div></body></html>
            """,
            raise_for_status=lambda: None,
        )

    monkeypatch.setattr(pakistan_code.httpx, "get", fake_get)

    results = search_pakistan_code(
        "fundamental rights",
        search_type="phrase",
    )

    assert "pakistancode.gov.pk" in captured["url"]
    assert captured["params"]["query"] == "fundamental rights"
    assert captured["params"]["type"] == "phrase"
    assert captured["params"]["search"] == "1"
    assert len(results) == 1


def test_search_rejects_external_redirect(monkeypatch):
    def fake_get(url, **kwargs):
        return SimpleNamespace(
            url="https://example.com/redirect",
            headers={"content-type": "text/html"},
            content=b"<html></html>",
            text="<html></html>",
            raise_for_status=lambda: None,
        )

    monkeypatch.setattr(pakistan_code.httpx, "get", fake_get)

    with pytest.raises(PakistanCodeSearchError):
        search_pakistan_code("fundamental rights")


def test_search_handles_http_error(monkeypatch):
    def fake_get(url, **kwargs):
        raise httpx.ConnectError("Connection failed")

    monkeypatch.setattr(pakistan_code.httpx, "get", fake_get)

    with pytest.raises(PakistanCodeSearchError):
        search_pakistan_code("fundamental rights")
