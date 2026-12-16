import re
import hashlib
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

def fetch_shc_judgment_text(source_url: str) -> str:
    """Retrieve and extract judgment text from SHC Word-compatible HTML."""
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
            raise SHCSearchError("Unexpected judgment redirect.")

        content_type = response.headers.get("content-type", "").lower()

        if "text/html" not in content_type:
            raise SHCSearchError("Judgment is not HTML content.")

        if len(response.content) > 10 * 1024 * 1024:
            raise SHCSearchError("Judgment document exceeds size limit.")

        soup = BeautifulSoup(response.content, "html.parser")

        for unwanted in soup(["script", "style", "head"]):
            unwanted.decompose()

        body = soup.find("body") or soup

        paragraphs = []
        for paragraph in body.find_all("p"):
            value = paragraph.get_text(" ", strip=True)
            value = re.sub(r"\s+", " ", value).strip()

            if value:
                paragraphs.append(value)

        if paragraphs:
            judgment_text = "\n\n".join(paragraphs)
        else:
            judgment_text = body.get_text(" ", strip=True)
            judgment_text = re.sub(r"\s+", " ", judgment_text).strip()

        if len(judgment_text) < 100:
            raise SHCSearchError("Insufficient judgment text extracted.")

        return judgment_text

    except httpx.HTTPError as exc:
        raise SHCSearchError(
            f"Sindh High Court judgment retrieval failed: {exc}"
        ) from exc

def update_shc_judgment_text(
    source_url: str,
    judgment_text: str,
    session_factory=None,
) -> bool:
    """Save extracted judgment text with hash and retrieval status."""
    from datetime import datetime, timezone

    if not _is_official_shc_url(source_url):
        raise SHCSearchError("Untrusted judgment source URL.")

    if not isinstance(judgment_text, str) or len(judgment_text.strip()) < 100:
        raise SHCSearchError("Judgment text is missing or too short.")

    if session_factory is None:
        from database import SessionLocal
        session_factory = SessionLocal

    from models.judgment import Judgment

    session = session_factory()

    try:
        judgment = (
            session.query(Judgment)
            .filter(Judgment.source_url == source_url)
            .first()
        )

        if judgment is None:
            return False

        normalized_text = judgment_text.strip()
        content_hash = hashlib.sha256(
            normalized_text.encode("utf-8")
        ).hexdigest()

        duplicate = (
            session.query(Judgment)
            .filter(
                Judgment.content_hash == content_hash,
                Judgment.id != judgment.id,
            )
            .first()
        )

        if duplicate is not None:
            judgment.retrieval_status = "duplicate"
            judgment.retrieval_error = (
                f"Same document content as judgment ID {duplicate.id}"
            )
            session.commit()
            return False

        judgment.judgment_text = normalized_text
        judgment.content_hash = content_hash
        judgment.retrieval_status = "downloaded"
        judgment.retrieval_error = None
        judgment.retrieved_at = datetime.now(timezone.utc)

        session.commit()
        return True

    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def download_shc_judgments_batch(
    limit: int = 5,
    retry_failed: bool = False,
) -> dict:
    """Download pending SHC judgments or explicitly retry failed ones."""
    if not isinstance(limit, int) or limit < 1 or limit > 25:
        raise ValueError("Batch limit must be between 1 and 25.")

    if not isinstance(retry_failed, bool):
        raise ValueError("retry_failed must be a boolean.")

    from database import SessionLocal
    from models.judgment import Judgment
    import time

    max_attempts = 3
    session = SessionLocal()

    try:
        query = session.query(Judgment).filter(
            Judgment.source_name == "Sindh High Court",
            Judgment.source_url.isnot(None),
            (Judgment.judgment_text.is_(None))
            | (Judgment.judgment_text == ""),
        )

        if retry_failed:
            query = query.filter(
                Judgment.retrieval_status == "failed",
                Judgment.retrieval_attempts < max_attempts,
            )
        else:
            query = query.filter(
                Judgment.retrieval_status == "pending"
            )

        records = (
            query.order_by(Judgment.id.asc())
            .limit(limit)
            .all()
        )

        targets = [
            (record.id, record.source_url)
            for record in records
        ]

    finally:
        session.close()

    result = {
        "selected": len(targets),
        "downloaded": 0,
        "duplicates": 0,
        "failed": 0,
        "errors": [],
    }

    for index, (record_id, source_url) in enumerate(targets):
        attempt_session = SessionLocal()

        try:
            record = attempt_session.query(Judgment).filter(
                Judgment.id == record_id
            ).first()

            if record is None:
                raise SHCSearchError("Judgment record no longer exists.")

            if record.retrieval_attempts >= max_attempts:
                continue

            record.retrieval_attempts += 1
            attempt_session.commit()

        except Exception:
            attempt_session.rollback()
            raise
        finally:
            attempt_session.close()

        try:
            # Unified extractor supports both HTML and PDF.
            judgment_text = fetch_shc_judgment_document_text(source_url)

            if update_shc_judgment_text(source_url, judgment_text):
                result["downloaded"] += 1
                print(
                    f"SUCCESS: Judgment ID {record_id} "
                    f"({len(judgment_text)} characters)"
                )
            else:
                result["duplicates"] += 1
                print(f"DUPLICATE: Judgment ID {record_id}")

        except Exception as exc:
            error_message = str(exc)[:4000]
            result["failed"] += 1
            result["errors"].append({
                "judgment_id": record_id,
                "error": error_message,
            })

            error_session = SessionLocal()
            try:
                record = error_session.query(Judgment).filter(
                    Judgment.id == record_id
                ).first()

                if record is not None:
                    record.retrieval_status = "failed"
                    record.retrieval_error = error_message
                    error_session.commit()
            except Exception:
                error_session.rollback()
                raise
            finally:
                error_session.close()

            print(f"FAILED: Judgment ID {record_id}: {error_message}")

        if index < len(targets) - 1:
            time.sleep(1)

    return result


def fetch_shc_judgment_document_text(source_url: str) -> str:
    """Fetch and extract text from official SHC HTML or PDF judgments."""
    from io import BytesIO
    from pypdf import PdfReader

    if not _is_official_shc_url(source_url):
        raise SHCSearchError("Judgment URL is not an official SHC URL.")

    headers = {"User-Agent": "LegalResearchAgent/1.0"}

    with httpx.Client(
        timeout=60,
        follow_redirects=True,
        verify=True,
        headers=headers,
    ) as client:
        response = client.get(source_url)
        response.raise_for_status()

    if not _is_official_shc_url(str(response.url)):
        raise SHCSearchError("Judgment redirected outside official SHC portal.")

    content = response.content
    content_type = response.headers.get("content-type", "").lower()

    if len(content) > 25 * 1024 * 1024:
        raise SHCSearchError("Judgment document exceeds 25 MB limit.")

    if content.startswith(b"%PDF") or "application/pdf" in content_type:
        if not content.startswith(b"%PDF"):
            raise SHCSearchError("PDF response has an invalid file signature.")

        reader = PdfReader(BytesIO(content))

        if reader.is_encrypted:
            raise SHCSearchError("Judgment PDF is encrypted.")

        extracted = "\n\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )

    elif "text/html" in content_type:
        soup = BeautifulSoup(content, "html.parser")

        for element in soup(["script", "style", "head"]):
            element.decompose()

        paragraphs = [
            " ".join(p.get_text(" ", strip=True).split())
            for p in soup.find_all("p")
        ]
        extracted = "\n\n".join(p for p in paragraphs if p)

        if len(extracted.strip()) < 100:
            body = soup.body or soup
            extracted = body.get_text("\n", strip=True)

    else:
        raise SHCSearchError(
            f"Unsupported judgment document content type: {content_type}"
        )

    extracted = extracted.strip()

    if len(extracted) < 100:
        raise SHCSearchError("Insufficient judgment text extracted.")

    return extracted
