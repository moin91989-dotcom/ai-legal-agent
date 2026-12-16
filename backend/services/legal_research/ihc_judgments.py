import hashlib
import json
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from io import BytesIO
from urllib.parse import urljoin, urlparse

import httpx
from pypdf import PdfReader


IHC_BASE_URL = "https://mis.ihc.gov.pk"
IHC_LATEST_URL = f"{IHC_BASE_URL}/ihc.asmx/GetLatestJgmntsNew"
IHC_SOURCE_NAME = "Islamabad High Court"
MAX_DOCUMENT_SIZE = 25 * 1024 * 1024
MAX_ATTEMPTS = 3


class IHCSearchError(Exception):
    pass


@dataclass
class IHCJudgmentRecord:
    case_number: str
    title: str
    court: str
    source_url: str
    source_name: str = IHC_SOURCE_NAME
    citation: str = ""
    judges: str = ""
    decision_date: date | None = None
    bench: str = ""


def _is_official_ihc_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return (
            parsed.scheme == "https"
            and parsed.hostname == "mis.ihc.gov.pk"
            and parsed.port in (None, 443)
            and not parsed.username
            and not parsed.password
        )
    except (TypeError, ValueError):
        return False


def _parse_ihc_date(value: str) -> date | None:
    if not value:
        return None

    for fmt in ("%d-%b-%Y", "%d-%B-%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue

    return None


def parse_ihc_judgment_listing(payload) -> list[IHCJudgmentRecord]:
    """Parse the JSON string returned inside the IHC ASMX response."""
    if isinstance(payload, dict):
        payload = payload.get("d")

    if isinstance(payload, str):
        if payload.strip() in ('"empty"', "empty", ""):
            return []
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise IHCSearchError("Invalid IHC judgment JSON response.") from exc

    if not isinstance(payload, list):
        raise IHCSearchError("Unexpected IHC judgment response format.")

    records = []
    seen_urls = set()

    for item in payload:
        if not isinstance(item, dict):
            continue

        attachment = item.get("ATTACHMENTS")
        if not isinstance(attachment, str) or not attachment.strip():
            continue

        source_url = urljoin(IHC_BASE_URL, attachment.strip())

        if not _is_official_ihc_url(source_url):
            raise IHCSearchError("Rejected non-official IHC attachment URL.")

        if source_url in seen_urls:
            continue
        seen_urls.add(source_url)

        case_number = str(item.get("CASENO") or "").strip()
        parties = str(item.get("PARTIES") or "").strip()
        bench = str(item.get("BENCHNAME") or "").strip()
        citation = str(item.get("O_CITATION") or "").strip()

        if not case_number:
            continue

        records.append(
            IHCJudgmentRecord(
                case_number=case_number,
                title=f"{case_number} — {parties}"[:500],
                court=IHC_SOURCE_NAME,
                source_url=source_url,
                citation=citation,
                judges=bench,
                decision_date=_parse_ihc_date(
                    str(item.get("DDATE") or "")
                ),
                bench=bench,
            )
        )

    return records


def fetch_ihc_judgment_listing() -> list[IHCJudgmentRecord]:
    """Fetch latest judgments from the official IHC ASMX service."""
    headers = {
        "User-Agent": "LegalResearchAgent/1.0",
        "Referer": f"{IHC_BASE_URL}/frmJgmnt?jgs=1",
    }

    try:
        with httpx.Client(
            timeout=60,
            follow_redirects=True,
            verify=True,
            headers=headers,
        ) as client:
            response = client.post(
                IHC_LATEST_URL,
                json={},
            )
            response.raise_for_status()

        if not _is_official_ihc_url(str(response.url)):
            raise IHCSearchError("IHC API redirected outside its official host.")

        if len(response.content) > MAX_DOCUMENT_SIZE:
            raise IHCSearchError("IHC listing response exceeds size limit.")

        data = response.json()
        return parse_ihc_judgment_listing(data)

    except httpx.HTTPError as exc:
        raise IHCSearchError(
            f"IHC judgment listing request failed: {exc}"
        ) from exc
    except ValueError as exc:
        raise IHCSearchError("Invalid IHC API response.") from exc


def save_ihc_judgment_records(
    records: list[IHCJudgmentRecord],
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
            if not _is_official_ihc_url(record.source_url):
                raise IHCSearchError("Rejected non-official IHC document URL.")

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
                    court=IHC_SOURCE_NAME,
                    source_url=record.source_url,
                    source_name=IHC_SOURCE_NAME,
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


def fetch_ihc_judgment_document_text(source_url: str) -> str:
    """Download and extract text from an official IHC PDF."""
    if not _is_official_ihc_url(source_url):
        raise IHCSearchError("Judgment URL is not an official IHC URL.")

    headers = {
        "User-Agent": "LegalResearchAgent/1.0",
        "Referer": f"{IHC_BASE_URL}/frmJgmnt?jgs=1",
    }

    try:
        with httpx.Client(
            timeout=60,
            follow_redirects=True,
            verify=True,
            headers=headers,
        ) as client:
            response = client.get(source_url)
            response.raise_for_status()

        if not _is_official_ihc_url(str(response.url)):
            raise IHCSearchError(
                "IHC document redirected outside the official host."
            )

        content = response.content
        content_type = response.headers.get("content-type", "").lower()

        if len(content) > MAX_DOCUMENT_SIZE:
            raise IHCSearchError("IHC judgment exceeds 25 MB limit.")

        if not content.startswith(b"%PDF"):
            raise IHCSearchError("IHC response is not a valid PDF.")

        if "application/pdf" not in content_type:
            raise IHCSearchError(
                f"Unexpected IHC document content type: {content_type}"
            )

        reader = PdfReader(BytesIO(content))

        if reader.is_encrypted:
            raise IHCSearchError("IHC judgment PDF is encrypted.")

        extracted = "\n\n".join(
            page.extract_text() or ""
            for page in reader.pages
        ).strip()

        if len(extracted) < 100:
            raise IHCSearchError("Insufficient IHC judgment text extracted.")

        return extracted

    except httpx.HTTPError as exc:
        raise IHCSearchError(
            f"IHC judgment download failed: {exc}"
        ) from exc


def update_ihc_judgment_text(
    source_url: str,
    judgment_text: str,
    session_factory=None,
) -> bool:
    if not _is_official_ihc_url(source_url):
        raise IHCSearchError("Untrusted IHC judgment source URL.")

    if not isinstance(judgment_text, str) or len(judgment_text.strip()) < 100:
        raise IHCSearchError("Judgment text is missing or too short.")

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
                Judgment.source_name == IHC_SOURCE_NAME,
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


def download_ihc_judgments_batch(
    limit: int = 5,
    retry_failed: bool = False,
) -> dict:
    """Download pending IHC judgments in controlled batches."""
    from database import SessionLocal
    from models.judgment import Judgment

    if not isinstance(limit, int) or limit < 1 or limit > 25:
        raise ValueError("Batch limit must be between 1 and 25.")

    if not isinstance(retry_failed, bool):
        raise ValueError("retry_failed must be a boolean.")

    session = SessionLocal()

    try:
        query = session.query(Judgment).filter(
            Judgment.source_name == IHC_SOURCE_NAME,
            Judgment.source_url.isnot(None),
            (Judgment.judgment_text.is_(None))
            | (Judgment.judgment_text == ""),
        )

        if retry_failed:
            query = query.filter(
                Judgment.retrieval_status == "failed",
                Judgment.retrieval_attempts < MAX_ATTEMPTS,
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
        targets = [(r.id, r.source_url) for r in records]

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
                raise IHCSearchError("Judgment record no longer exists.")

            if record.retrieval_attempts >= MAX_ATTEMPTS:
                continue

            record.retrieval_attempts += 1
            attempt_session.commit()

        except Exception:
            attempt_session.rollback()
            raise
        finally:
            attempt_session.close()

        try:
            judgment_text = fetch_ihc_judgment_document_text(source_url)

            if update_ihc_judgment_text(source_url, judgment_text):
                result["downloaded"] += 1
                print(
                    f"SUCCESS: IHC Judgment ID {record_id} "
                    f"({len(judgment_text)} characters)"
                )
            else:
                result["duplicates"] += 1
                print(f"DUPLICATE: IHC Judgment ID {record_id}")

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

            print(f"FAILED: IHC Judgment ID {record_id}: {error_message}")

        if index < len(targets) - 1:
            time.sleep(1)

    return result
