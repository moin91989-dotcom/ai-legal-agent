from urllib.parse import urljoin, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup

from services.legal_research.source_registry import identify_legal_source


PAKISTAN_CODE_SEARCH_URL = "https://www.pakistancode.gov.pk/english/sHyuRsF"

REQUEST_TIMEOUT = 30
MAX_RESPONSE_SIZE = 5 * 1024 * 1024
MAX_QUERY_LENGTH = 1000
MAX_RESULTS_LIMIT = 50

ALLOWED_SEARCH_TYPES = {"phrase", "and", "or"}


class PakistanCodeSearchError(Exception):
    pass


def _is_official_host(url: str) -> bool:
    try:
        hostname = (urlparse(url).hostname or "").lower().rstrip(".")
        return (
            hostname == "pakistancode.gov.pk"
            or hostname.endswith(".pakistancode.gov.pk")
        )
    except ValueError:
        return False


def _normalize_official_url(href: str) -> str | None:
    if not isinstance(href, str) or not href.strip():
        return None

    try:
        url = urljoin(PAKISTAN_CODE_SEARCH_URL, href.strip())
        parsed = urlparse(url)

        if parsed.scheme.lower() not in {"http", "https"}:
            return None

        if not _is_official_host(url):
            return None

        if not parsed.path.startswith("/english/"):
            return None

        if parsed.path.rstrip("/") == "/english/sHyuRsF":
            return None

        return urlunparse((
            "https",
            parsed.netloc.lower(),
            parsed.path,
            parsed.params,
            parsed.query,
            "",
        ))

    except ValueError:
        return None


def _extract_search_results(
    html: str,
    max_results: int = 10,
) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    results_container = soup.find("div", id="results")

    if results_container is None:
        return []

    results = []
    seen_urls = set()

    for panel in results_container.select("div.panel.panel-warning"):
        heading = panel.select_one(".panel-heading")

        if heading is None:
            continue

        anchor = heading.find("a", href=True)

        if anchor is None:
            continue

        result_url = _normalize_official_url(anchor["href"])

        if not result_url or result_url in seen_urls:
            continue

        title = anchor.get_text(" ", strip=True)

        if not title or len(title) < 3:
            continue

        source = identify_legal_source(result_url)

        if source is None:
            continue

        panel_text = panel.get_text(" ", strip=True)
        description = panel_text.replace(title, "", 1).strip()

        seen_urls.add(result_url)

        results.append({
            "title": title[:500],
            "description": description[:3000],
            "source_url": result_url,
            "source_name": source.name,
            "issuing_authority": source.authority,
            "jurisdiction": source.jurisdiction,
            "source_type": source.source_type,
            "verification_status": "unverified",
        })

        if len(results) >= max_results:
            break

    return results

def search_pakistan_code(
    query: str,
    search_type: str = "phrase",
    max_results: int = 10,
) -> list[dict]:
    if not isinstance(query, str) or not query.strip():
        raise PakistanCodeSearchError("Search query cannot be empty.")

    query = query.strip()

    if len(query) > MAX_QUERY_LENGTH:
        raise PakistanCodeSearchError("Search query is too long.")

    if search_type not in ALLOWED_SEARCH_TYPES:
        raise PakistanCodeSearchError("Unsupported search type.")

    if (
        not isinstance(max_results, int)
        or isinstance(max_results, bool)
        or not 1 <= max_results <= MAX_RESULTS_LIMIT
    ):
        raise PakistanCodeSearchError("Invalid maximum result count.")

    params = {
        "query": query,
        "type": search_type,
        "search": "1",
    }

    try:
        response = httpx.get(
            PAKISTAN_CODE_SEARCH_URL,
            params=params,
            timeout=REQUEST_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0"},
        )

        response.raise_for_status()

        if not _is_official_host(str(response.url)):
            raise PakistanCodeSearchError(
                "Search request redirected outside the official domain."
            )

        content_type = response.headers.get("content-type", "").lower()

        if "text/html" not in content_type:
            raise PakistanCodeSearchError(
                "Pakistan Code returned an unexpected response type."
            )

        if len(response.content) > MAX_RESPONSE_SIZE:
            raise PakistanCodeSearchError(
                "Pakistan Code response exceeds the allowed size."
            )

        return _extract_search_results(
            response.text,
            max_results=max_results,
        )

    except PakistanCodeSearchError:
        raise

    except httpx.HTTPError as exc:
        raise PakistanCodeSearchError(
            f"Pakistan Code search request failed: {exc}"
        ) from exc

def fetch_legislation_pdf_url(detail_url: str) -> str:
    """Fetch an official Pakistan Code detail page and return its direct PDF URL."""
    if not isinstance(detail_url, str) or not detail_url.strip():
        raise PakistanCodeSearchError("A valid legislation detail URL is required.")

    parsed_detail = urlparse(detail_url.strip())

    if (
        parsed_detail.scheme.lower() != "https"
        or not _is_official_host(detail_url)
        or not parsed_detail.path.startswith("/english/")
    ):
        raise PakistanCodeSearchError("Invalid official legislation detail URL.")

    try:
        response = httpx.get(
            detail_url.strip(),
            timeout=REQUEST_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        response.raise_for_status()

        if not _is_official_host(str(response.url)):
            raise PakistanCodeSearchError("Detail page redirected to an external domain.")

        if not response.headers.get("content-type", "").lower().startswith("text/html"):
            raise PakistanCodeSearchError("Detail page did not return HTML.")

        if len(response.content) > MAX_RESPONSE_SIZE:
            raise PakistanCodeSearchError("Detail page exceeds the allowed size.")

        soup = BeautifulSoup(response.text, "html.parser")

        for tag in soup.find_all(["a", "iframe", "embed", "object"]):
            value = tag.get("href") or tag.get("src") or tag.get("data")

            if not value:
                continue

            pdf_url = urljoin(str(response.url), value.strip())
            parsed_pdf = urlparse(pdf_url)

            if (
                parsed_pdf.scheme.lower() not in {"http", "https"}
                or not _is_official_host(pdf_url)
                or "/pdffiles/" not in parsed_pdf.path.lower()
                or not parsed_pdf.path.lower().endswith(".pdf")
            ):
                continue

            return urlunparse(parsed_pdf._replace(
                scheme="https",
                fragment="",
            ))

        raise PakistanCodeSearchError("No official PDF link found on the detail page.")

    except httpx.HTTPError as exc:
        raise PakistanCodeSearchError(
            f"Could not retrieve legislation detail page: {exc}"
        ) from exc
