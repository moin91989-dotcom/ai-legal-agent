import re
from dataclasses import dataclass
from datetime import datetime, date
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, NavigableString


LHC_LISTING_URL = (
    "https://data.lhc.gov.pk/reported_judgments/"
    "judgments_approved_for_reporting"
)
LHC_RESULTS_URL = (
    "https://data.lhc.gov.pk/dynamic/"
    "approved_judgments_result_new.php"
)
LHC_SEARCH_HOST = "data.lhc.gov.pk"
LHC_DOCUMENT_HOST = "sys.lhc.gov.pk"
MAX_LISTING_SIZE = 25 * 1024 * 1024


class LHCSearchError(Exception):
    """Raised when the Lahore High Court source cannot be processed."""


@dataclass
class LHCJudgmentRecord:
    case_number: str | None
    title: str
    court: str
    source_url: str
    source_name: str = "Lahore High Court"
    citation: str | None = None
    judges: str | None = None
    decision_date: date | None = None
    bench: str | None = None


def _is_official_lhc_url(url: str, document: bool = False) -> bool:
    try:
        parsed = urlparse(url)
        allowed_host = (
            LHC_DOCUMENT_HOST if document else LHC_SEARCH_HOST
        )
        return (
            parsed.scheme == "https"
            and parsed.hostname == allowed_host
            and parsed.port in (None, 443)
            and parsed.username is None
            and parsed.password is None
        )
    except (ValueError, TypeError):
        return False


def parse_lhc_judgment_listing(
    html: str,
) -> list[LHCJudgmentRecord]:
    if not isinstance(html, str) or not html.strip():
        raise LHCSearchError("Empty LHC judgment listing HTML.")

    soup = BeautifulSoup(html, "html.parser")
    records = []
    seen_urls = set()

    for row in soup.find_all("tr"):
        anchor = row.find(
            "a",
            href=lambda href: (
                href and ".pdf" in href.lower()
            ),
        )

        if anchor is None:
            continue

        source_url = urljoin(LHC_RESULTS_URL, anchor["href"].strip())

        if not _is_official_lhc_url(source_url, document=True):
            continue

        if source_url in seen_urls:
            continue

        cells = row.find_all("td")

        if len(cells) < 8:
            continue

        seen_urls.add(source_url)

        case_cell = cells[1].get_text("\n", strip=True)
        case_lines = [
            line.strip() for line in case_cell.splitlines()
            if line.strip()
        ]

        case_number = case_lines[-1] if len(case_lines) > 1 else None
        case_type = case_lines[0] if case_lines else ""

        parties = cells[2].get_text(" ", strip=True)
        judge = str(next((item for item in cells[3].contents if isinstance(item, NavigableString) and str(item).strip()), "")).strip()
        date_text = cells[4].get_text(" ", strip=True)
        citation = cells[5].get_text(" ", strip=True)
        other_citation = cells[6].get_text(" ", strip=True)

        decision_date = None
        try:
            decision_date = datetime.strptime(
                date_text, "%d-%m-%Y"
            ).date()
        except ValueError:
            pass

        bench_match = re.search(r"\[([^\]]+)\]", other_citation)
        bench = bench_match.group(1) if bench_match else None

        title_parts = [part for part in (case_type, parties) if part]
        title = " — ".join(title_parts)

        if not title:
            title = "Lahore High Court judgment"

        records.append(
            LHCJudgmentRecord(
                case_number=case_number,
                title=title[:500],
                court="Lahore High Court",
                source_url=source_url,
                citation=citation or None,
                judges=judge or None,
                decision_date=decision_date,
                bench=bench,
            )
        )

    return records


def fetch_lhc_judgment_listing(
    year: int,
    case_number: str = "",
    citation: str = "",
    party_name: str = "",
    court_name: str = "All Courts",
) -> list[LHCJudgmentRecord]:
    if not isinstance(year, int) or not 1900 <= year <= 2100:
        raise ValueError("Year must be a valid four-digit year.")

    params = {
        "year": str(year),
        "debug": "0",
        "courtName": court_name,
        "caseNumber": case_number,
        "citationTag": citation,
        "partyName": party_name,
        "decisionDate0": "",
        "decisionDate1": "",
        "uploadDate": "",
        "uploadDate1": "",
    }

    headers = {
        "User-Agent": "LegalResearchAgent/1.0",
        "Referer": LHC_LISTING_URL,
    }

    try:
        with httpx.Client(
            timeout=60,
            follow_redirects=True,
            verify=True,
            headers=headers,
        ) as client:
            response = client.get(LHC_RESULTS_URL, params=params)
            response.raise_for_status()

            if not _is_official_lhc_url(str(response.url)):
                raise LHCSearchError(
                    "Unexpected LHC listing redirect."
                )

            content_type = response.headers.get(
                "content-type", ""
            ).lower()

            if "text/html" not in content_type:
                raise LHCSearchError(
                    "Unexpected LHC listing content type."
                )

            if len(response.content) > MAX_LISTING_SIZE:
                raise LHCSearchError(
                    "LHC listing response exceeds size limit."
                )

            return parse_lhc_judgment_listing(response.text)

    except httpx.HTTPError as exc:
        raise LHCSearchError(
            f"Lahore High Court listing request failed: {exc}"
        ) from exc


def save_lhc_judgment_records(
    records: list[LHCJudgmentRecord],
    session_factory=None,
) -> dict:
    if session_factory is None:
        from database import SessionLocal
        session_factory = SessionLocal

    from models.judgment import Judgment

    session = session_factory()
    inserted = 0
    skipped = 0

    try:
        for record in records:
            if not _is_official_lhc_url(
                record.source_url, document=True
            ):
                raise LHCSearchError(
                    "Rejected non-official LHC document URL."
                )

            existing = (
                session.query(Judgment)
                .filter(Judgment.source_url == record.source_url)
                .first()
            )

            if existing:
                skipped += 1
                continue

            session.add(
                Judgment(
                    title=record.title[:500],
                    case_number=record.case_number,
                    court=record.court,
                    source_url=record.source_url,
                    source_name=record.source_name,
                    citation=record.citation,
                    judges=record.judges,
                    decision_date=record.decision_date,
                    bench=record.bench,
                    verification_status="unverified",
                    retrieval_status="pending",
                )
            )
            inserted += 1

        session.commit()

        return {
            "inserted": inserted,
            "skipped": skipped,
            "total_processed": len(records),
        }

    except Exception:
        session.rollback()
        raise

    finally:
        session.close()





def fetch_lhc_judgment_document_text(source_url: str) -> str:
    """Fetch and extract text from official LHC PDF judgments."""
    from io import BytesIO
    from pypdf import PdfReader

    if not _is_official_lhc_url(source_url, document=True):
        raise LHCSearchError("Judgment URL is not an official LHC document URL.")

    headers = {"User-Agent": "LegalResearchAgent/1.0"}

    try:
        with httpx.Client(
            timeout=60,
            follow_redirects=True,
            verify=True,
            headers=headers,
        ) as client:
            response = client.get(source_url)
            response.raise_for_status()

        if not _is_official_lhc_url(str(response.url), document=True):
            raise LHCSearchError(
                "Judgment redirected outside the official LHC document host."
            )

        content = response.content
        content_type = response.headers.get("content-type", "").lower()

        if len(content) > 25 * 1024 * 1024:
            raise LHCSearchError("Judgment document exceeds 25 MB limit.")

        if not content.startswith(b"%PDF"):
            raise LHCSearchError("LHC judgment response is not a valid PDF.")

        if "application/pdf" not in content_type:
            raise LHCSearchError(
                f"Unexpected LHC document content type: {content_type}"
            )

        reader = PdfReader(BytesIO(content))

        if reader.is_encrypted:
            raise LHCSearchError("Judgment PDF is encrypted.")

        extracted = "\n\n".join(
            page.extract_text() or ""
            for page in reader.pages
        ).strip()

        if len(extracted) < 100:
            raise LHCSearchError("Insufficient judgment text extracted.")

        return extracted

    except httpx.HTTPError as exc:
        raise LHCSearchError(
            f"LHC judgment download failed: {exc}"
        ) from exc

def update_lhc_judgment_text(
    source_url: str,
    judgment_text: str,
    session_factory=None,
) -> bool:
    """Save extracted LHC judgment text with hash and retrieval status."""
    from datetime import datetime, timezone
    import hashlib

    if not _is_official_lhc_url(source_url, document=True):
        raise LHCSearchError("Untrusted LHC judgment source URL.")

    if not isinstance(judgment_text, str) or len(judgment_text.strip()) < 100:
        raise LHCSearchError("Judgment text is missing or too short.")

    if session_factory is None:
        from database import SessionLocal
        session_factory = SessionLocal

    from models.judgment import Judgment

    session = session_factory()

    try:
        judgment = (
            session.query(Judgment)
            .filter(
                Judgment.source_url == source_url,
                Judgment.source_name == "Lahore High Court",
            )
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

def download_lhc_judgments_batch(
    limit: int = 5,
    retry_failed: bool = False,
) -> dict:
    """Download pending LHC judgments in controlled batches."""
    import time
    from database import SessionLocal
    from models.judgment import Judgment

    if not isinstance(limit, int) or limit < 1 or limit > 25:
        raise ValueError("Batch limit must be between 1 and 25.")

    if not isinstance(retry_failed, bool):
        raise ValueError("retry_failed must be a boolean.")

    max_attempts = 3
    session = SessionLocal()

    try:
        query = session.query(Judgment).filter(
            Judgment.source_name == "Lahore High Court",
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
            record = (
                attempt_session.query(Judgment)
                .filter(Judgment.id == record_id)
                .first()
            )

            if record is None:
                raise LHCSearchError("Judgment record no longer exists.")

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
            judgment_text = fetch_lhc_judgment_document_text(source_url)

            if update_lhc_judgment_text(source_url, judgment_text):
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
                record = (
                    error_session.query(Judgment)
                    .filter(Judgment.id == record_id)
                    .first()
                )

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
