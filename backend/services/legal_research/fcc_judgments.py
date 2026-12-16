import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime
from io import BytesIO
from urllib.parse import urlparse

import httpx
from pypdf import PdfReader


FCC_HOST = "fccp.gov.pk"
FCC_API_BASE = "https://fccp.gov.pk/api/public/site"
FCC_LISTING_URL = FCC_API_BASE + "/publications"
FCC_FILE_URL = FCC_API_BASE + "/files"
FCC_MAX_PDF_SIZE = 25 * 1024 * 1024
FCC_PAGE_SIZE = 200
FCC_TIMEOUT = 60
FCC_USER_AGENT = "LegalResearchAgent/1.0"


class FCCJudgmentError(Exception):
    """Raised when the official FCC source cannot be processed."""


@dataclass
class FCCJudgmentRecord:
    key: str
    title: str
    source_url: str
    court: str = "Federal Constitutional Court"
    source_name: str = "Federal Constitutional Court"
    case_number: str | None = None
    judges: str | None = None
    decision_date: date | None = None
    document_type: str | None = None
    approved_for_reporting: bool | None = None


def _is_official_fcc_url(url: str, pdf: bool = False) -> bool:
    try:
        parsed = urlparse(url)

        if (
            parsed.scheme != "https"
            or parsed.hostname != FCC_HOST
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (None, 443)
        ):
            return False

        if pdf and not re.fullmatch(
            r"/api/public/site/files/[a-fA-F0-9]{64}",
            parsed.path,
        ):
            return False

        return True

    except (ValueError, TypeError):
        return False


def _parse_fcc_date(value) -> date | None:
    if not value:
        return None

    if isinstance(value, date) and not isinstance(value, datetime):
        return value

    if not isinstance(value, str):
        return None

    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        ).date()
    except ValueError:
        return None


def _parse_fcc_item(item: dict) -> FCCJudgmentRecord | None:
    if not isinstance(item, dict):
        return None

    body = item.get("body") or {}
    if not isinstance(body, dict):
        return None

    key = item.get("key")
    file_id = body.get("file")
    title = body.get("title")

    if not all(
        isinstance(value, str) and value.strip()
        for value in (key, file_id, title)
    ):
        return None

    file_id = file_id.strip()

    if not re.fullmatch(r"[a-fA-F0-9]{64}", file_id):
        return None

    source_url = f"{FCC_FILE_URL}/{file_id}"

    if not _is_official_fcc_url(source_url, pdf=True):
        return None

    authors = body.get("authors") or []
    if isinstance(authors, list):
        judges = ", ".join(
            str(author).strip()
            for author in authors
            if str(author).strip()
        ) or None
    else:
        judges = str(authors).strip() or None

    approved = body.get("approvedForReporting")
    if not isinstance(approved, bool):
        approved = None

    return FCCJudgmentRecord(
        key=key.strip(),
        title=title.strip()[:500],
        source_url=source_url,
        judges=judges,
        decision_date=_parse_fcc_date(body.get("issuedAt")),
        document_type=item.get("kind"),
        approved_for_reporting=approved,
    )


def fetch_fcc_judgment_records(
    kinds: str = "judgement,order",
    client=None,
) -> list[FCCJudgmentRecord]:
    """Retrieve all available FCC records using cursor pagination."""

    allowed_kinds = {"judgement", "order", "judgement,order"}

    if kinds not in allowed_kinds:
        raise FCCJudgmentError("Unsupported FCC publication kind.")

    url = f"{FCC_LISTING_URL}/{kinds}"
    records = []
    seen_cursors = set()
    seen_keys = set()
    params = {"size": FCC_PAGE_SIZE}
    owned_client = client is None

    if owned_client:
        client = httpx.Client(
            timeout=FCC_TIMEOUT,
            follow_redirects=True,
            verify=True,
            headers={"User-Agent": FCC_USER_AGENT},
        )

    try:
        while True:
            response = client.get(url, params=params)
            response.raise_for_status()

            if not _is_official_fcc_url(str(response.url)):
                raise FCCJudgmentError(
                    "FCC listing redirected outside the official domain."
                )

            try:
                data = response.json()
            except ValueError as exc:
                raise FCCJudgmentError(
                    "FCC listing returned invalid JSON."
                ) from exc

            if not isinstance(data, dict):
                raise FCCJudgmentError("Invalid FCC listing structure.")

            items = data.get("items")
            if not isinstance(items, list):
                raise FCCJudgmentError("FCC listing items are missing.")

            for item in items:
                record = _parse_fcc_item(item)

                if record is None or record.key in seen_keys:
                    continue

                seen_keys.add(record.key)
                records.append(record)

            cursor = data.get("next")

            if not cursor:
                break

            if not isinstance(cursor, str) or cursor in seen_cursors:
                raise FCCJudgmentError(
                    "Invalid or repeated FCC pagination cursor."
                )

            seen_cursors.add(cursor)
            params = {
                "size": FCC_PAGE_SIZE,
                "cursor": cursor,
            }

        return records

    except httpx.HTTPError as exc:
        raise FCCJudgmentError(
            f"FCC listing request failed: {exc}"
        ) from exc

    finally:
        if owned_client:
            client.close()


def fetch_fcc_judgment_document_text(source_url: str) -> str:
    """Download and extract text from an official FCC PDF."""

    if not _is_official_fcc_url(source_url, pdf=True):
        raise FCCJudgmentError("Rejected non-official FCC PDF URL.")

    headers = {"User-Agent": FCC_USER_AGENT}

    try:
        with httpx.Client(
            timeout=FCC_TIMEOUT,
            follow_redirects=True,
            verify=True,
            headers=headers,
        ) as client:
            with client.stream("GET", source_url) as response:
                response.raise_for_status()

                if not _is_official_fcc_url(
                    str(response.url), pdf=True
                ):
                    raise FCCJudgmentError(
                        "FCC PDF redirected outside its official file endpoint."
                    )

                content_type = response.headers.get(
                    "content-type", ""
                ).lower()

                if "application/pdf" not in content_type:
                    raise FCCJudgmentError(
                        "FCC document response is not a PDF."
                    )

                content_length = response.headers.get("content-length")
                if content_length:
                    try:
                        if int(content_length) > FCC_MAX_PDF_SIZE:
                            raise FCCJudgmentError(
                                "FCC PDF exceeds the 25 MB size limit."
                            )
                    except ValueError:
                        pass

                chunks = []
                total_size = 0

                for chunk in response.iter_bytes():
                    total_size += len(chunk)

                    if total_size > FCC_MAX_PDF_SIZE:
                        raise FCCJudgmentError(
                            "FCC PDF exceeds the 25 MB size limit."
                        )

                    chunks.append(chunk)

        content = b"".join(chunks)

        if not content.startswith(b"%PDF-"):
            raise FCCJudgmentError("FCC document has an invalid PDF signature.")

        reader = PdfReader(BytesIO(content))

        if reader.is_encrypted:
            raise FCCJudgmentError("Encrypted FCC PDFs are not supported.")

        return "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        ).strip()

    except httpx.HTTPError as exc:
        raise FCCJudgmentError(
            f"FCC PDF download failed: {exc}"
        ) from exc


def save_fcc_judgment_records(
    records: list[FCCJudgmentRecord],
    session_factory=None,
) -> dict:
    """Save FCC metadata using the existing Judgment database model."""

    if session_factory is None:
        from database import SessionLocal
        session_factory = SessionLocal

    from models.judgment import Judgment

    session = session_factory()
    inserted = 0
    skipped = 0

    try:
        for record in records:
            if not _is_official_fcc_url(
                record.source_url, pdf=True
            ):
                raise FCCJudgmentError(
                    "Rejected non-official FCC document URL."
                )

            existing = (
                session.query(Judgment)
                .filter(Judgment.source_url == record.source_url)
                .first()
            )

            if existing:
                skipped += 1
                continue

            content_hash = record.source_url.rsplit("/", 1)[-1]
            existing_hash = (
                session.query(Judgment)
                .filter(Judgment.content_hash == content_hash)
                .first()
            )
            if existing_hash:
                skipped += 1
                continue

            session.add(
                Judgment(
                    title=record.title[:500],
                    case_number=record.case_number,
                    court=record.court,
                    source_url=record.source_url,
                    source_name=record.source_name,
                    content_hash=content_hash,
                    judges=record.judges,
                    decision_date=record.decision_date,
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


def calculate_fcc_content_hash(content: bytes) -> str:
    """Calculate SHA-256 for a downloaded FCC document."""
    return hashlib.sha256(content).hexdigest()
