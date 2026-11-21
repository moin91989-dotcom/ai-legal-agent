import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup


SHC_BASE_URL = "https://caselaw.shc.gov.pk/caselaw/"
SHC_LISTING_URL = (
    "https://caselaw.shc.gov.pk/caselaw/public/top-trend-judgements"
)
SHC_HOST = "caselaw.shc.gov.pk"


class SHCSearchError(Exception):
    """Raised when the Sindh High Court source cannot be processed."""


@dataclass
class SHCJudgmentRecord:
    case_number: str | None
    title: str
    court: str
    source_url: str
    source_name: str = "Sindh High Court"
    verification_status: str = "unverified"
    document_available: bool = False


def _is_official_shc_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return (
            parsed.scheme == "https"
            and parsed.hostname == SHC_HOST
            and parsed.port in (None, 443)
        )
    except ValueError:
        return False


def parse_shc_judgment_listing(html: str) -> list[SHCJudgmentRecord]:
    if not isinstance(html, str) or not html.strip():
        raise SHCSearchError("Empty judgment listing HTML.")

    soup = BeautifulSoup(html, "html.parser")
    records = []
    seen_urls = set()

    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()

        if "view-file/" not in href:
            continue

        source_url = urljoin(SHC_BASE_URL, href)

        if not _is_official_shc_url(source_url):
            continue

        if source_url in seen_urls:
            continue

        seen_urls.add(source_url)

        row = anchor.find_parent("tr")
        container = row if row else anchor.parent

        text = re.sub(
            r"\s+",
            " ",
            container.get_text(" ", strip=True)
        ).strip()

        if not text:
            text = anchor.get_text(" ", strip=True)

        case_match = re.search(
            r"\b(\d{1,6}\s*/\s*\d{4})\b",
            text
        )

        case_number = None
        title = text

        if case_match:
            case_number = re.sub(r"\s+", "", case_match.group(1))
            title = text[case_match.end():].strip(" :-|")

        if not title:
            title = "Judgment record " + (case_number or "unknown")

        records.append(
            SHCJudgmentRecord(
                case_number=case_number,
                title=title[:500],
                court="Sindh High Court",
                source_url=source_url,
            )
        )

    return records


def fetch_shc_judgment_listing() -> list[SHCJudgmentRecord]:
    try:
        with httpx.Client(
            timeout=45,
            follow_redirects=True,
            verify=True,
            headers={"User-Agent": "LegalResearchAgent/1.0"},
        ) as client:
            response = client.get(SHC_LISTING_URL)
            response.raise_for_status()

            if not _is_official_shc_url(str(response.url)):
                raise SHCSearchError("Unexpected listing redirect.")

            content_type = response.headers.get("content-type", "")
            if "text/html" not in content_type.lower():
                raise SHCSearchError("Unexpected listing content type.")

            if len(response.content) > 10 * 1024 * 1024:
                raise SHCSearchError("Listing response exceeds size limit.")

            return parse_shc_judgment_listing(response.text)

    except httpx.HTTPError as exc:
        raise SHCSearchError(
            f"Sindh High Court listing request failed: {exc}"
        ) from exc


def check_shc_document(source_url: str) -> bool:
    if not _is_official_shc_url(source_url):
        raise SHCSearchError("Untrusted judgment document URL.")

    try:
        response = httpx.get(
            source_url,
            timeout=45,
            follow_redirects=True,
            verify=True,
            headers={"User-Agent": "LegalResearchAgent/1.0"},
        )
        response.raise_for_status()

        if not _is_official_shc_url(str(response.url)):
            return False

        content_type = response.headers.get("content-type", "").lower()

        return (
            "application/pdf" in content_type
            and response.content.startswith(b"%PDF-")
        )

    except httpx.HTTPError:
        return False
from sqlalchemy.orm import Session
from models.judgment import Judgment


def save_shc_judgment_records(
    db: Session,
    records: list[SHCJudgmentRecord],
) -> dict:
    inserted = 0
    skipped = 0

    for record in records:
        if not _is_official_shc_url(record.source_url):
            raise SHCSearchError("Rejected non-official judgment URL.")

        existing = (
            db.query(Judgment)
            .filter(Judgment.source_url == record.source_url)
            .first()
        )

        if existing:
            skipped += 1
            continue

        judgment = Judgment(
            title=record.title[:500],
            case_number=record.case_number,
            court=record.court,
            source_url=record.source_url,
            source_name=record.source_name,
            verification_status="unverified",
            judgment_text=None,
            citation=None,
            decision_date=None,
            content_hash=None,
        )

        db.add(judgment)
        inserted += 1

    db.flush()

    return {
        "inserted": inserted,
        "skipped": skipped,
        "total_processed": len(records),
    }


def save_shc_judgment_records(records, session_factory=None) -> int:
    """Save SHC metadata records without duplicating existing source URLs."""
    if session_factory is None:
        from database import SessionLocal
        session_factory = SessionLocal

    from models.judgment import Judgment

    session = session_factory()
    inserted = 0

    try:
        for record in records:
            existing = (
                session.query(Judgment)
                .filter(Judgment.source_url == record.source_url)
                .first()
            )

            if existing:
                continue

            judgment = Judgment(
                title=record.title[:500],
                case_number=record.case_number,
                court=record.court,
                source_url=record.source_url,
                source_name=record.source_name,
                verification_status="unverified",
            )

            session.add(judgment)
            inserted += 1

        session.commit()
        return inserted

    except Exception:
        session.rollback()
        raise

    finally:
        session.close()
