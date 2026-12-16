import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader


SC_HOSTS = {"scp.gov.pk", "www.scp.gov.pk"}
SC_LISTING_URL = "https://scp.gov.pk/LatestJudgments"
SC_MAX_PDF_SIZE = 25 * 1024 * 1024
SC_TIMEOUT = 60


class SCJudgmentError(Exception):
    pass


@dataclass
class SCJudgmentRecord:
    case_number: str
    title: str
    source_url: str
    subject: str = ""
    judges: str = ""
    decision_date: str = ""
    upload_date: str = ""
    citation: str = ""
    sc_citation: str = ""
    court: str = "Supreme Court of Pakistan"
    source_name: str = "Supreme Court of Pakistan"


def _is_official_sc_url(url: str, pdf: bool = False) -> bool:
    try:
        parsed = urlparse(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in SC_HOSTS
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
        ):
            return False

        if pdf and not parsed.path.lower().startswith("/judgments/"):
            return False

        return True
    except (ValueError, TypeError):
        return False


def parse_sc_judgment_listing(html: str) -> list[SCJudgmentRecord]:
    if not isinstance(html, str) or not html.strip():
        raise SCJudgmentError("Empty Supreme Court listing response.")

    soup = BeautifulSoup(html, "html.parser")
    records = []
    seen_urls = set()

    for table in soup.find_all("table"):
        headers = [
            cell.get_text(" ", strip=True).lower()
            for cell in table.find_all("tr")[:1][0].find_all(["th", "td"])
        ] if table.find_all("tr") else []

        if not any("case no" in h for h in headers):
            continue

        for row in table.find_all("tr"):
            cells = row.find_all("td")
            if len(cells) < 10:
                continue

            links = cells[-1].find_all("a", href=True)
            pdf_link = next(
                (
                    link for link in links
                    if "pdf" in link.get_text(" ", strip=True).lower()
                    or ".pdf" in link["href"].lower()
                ),
                None,
            )
            if not pdf_link:
                continue

            pdf_url = urljoin(SC_LISTING_URL, pdf_link["href"])
            if not _is_official_sc_url(pdf_url, pdf=True):
                continue
            if pdf_url in seen_urls:
                continue

            seen_urls.add(pdf_url)

            values = [cell.get_text(" ", strip=True) for cell in cells]

            records.append(
                SCJudgmentRecord(
                    subject=values[1],
                    case_number=values[2],
                    title=values[3],
                    judges=values[4],
                    decision_date=values[5],
                    upload_date=values[6],
                    citation=values[7],
                    sc_citation=values[8],
                    source_url=pdf_url,
                )
            )

    if not records:
        raise SCJudgmentError(
            "No Supreme Court judgment records found in listing."
        )

    return records


def fetch_sc_judgment_records() -> list[SCJudgmentRecord]:
    try:
        with httpx.Client(
            timeout=SC_TIMEOUT,
            follow_redirects=True,
            verify=True,
            headers={"User-Agent": "LegalResearchAgent/1.0"},
        ) as client:
            response = client.get(SC_LISTING_URL)
            response.raise_for_status()

            if not _is_official_sc_url(str(response.url)):
                raise SCJudgmentError("Unexpected Supreme Court listing host.")

            if len(response.content) > 10 * 1024 * 1024:
                raise SCJudgmentError("Supreme Court listing exceeds size limit.")

            if "html" not in response.headers.get("content-type", "").lower():
                raise SCJudgmentError("Supreme Court response is not HTML.")

            return parse_sc_judgment_listing(response.text)

    except httpx.HTTPError as exc:
        raise SCJudgmentError(
            f"Supreme Court listing request failed: {exc}"
        ) from exc


def fetch_sc_judgment_document_text(source_url: str) -> str:
    if not _is_official_sc_url(source_url, pdf=True):
        raise SCJudgmentError("Rejected non-official Supreme Court PDF URL.")

    try:
        with httpx.Client(
            timeout=SC_TIMEOUT,
            follow_redirects=True,
            verify=True,
            headers={"User-Agent": "LegalResearchAgent/1.0"},
        ) as client:
            with client.stream("GET", source_url) as response:
                response.raise_for_status()

                if not _is_official_sc_url(str(response.url), pdf=True):
                    raise SCJudgmentError("PDF redirected outside official host.")

                content_type = response.headers.get("content-type", "").lower()
                if "application/pdf" not in content_type:
                    raise SCJudgmentError("Supreme Court response is not a PDF.")

                content = bytearray()
                for chunk in response.iter_bytes():
                    content.extend(chunk)
                    if len(content) > SC_MAX_PDF_SIZE:
                        raise SCJudgmentError("PDF exceeds 25 MB limit.")

        if not content.startswith(b"%PDF-"):
            raise SCJudgmentError("Invalid Supreme Court PDF signature.")

        reader = PdfReader(BytesIO(bytes(content)))
        if reader.is_encrypted:
            raise SCJudgmentError("Encrypted PDF is not supported.")

        extracted = "\n\n".join(
            page.extract_text() or "" for page in reader.pages
        ).strip()

        if len(extracted) < 100:
            raise SCJudgmentError("Insufficient judgment text extracted.")

        return extracted

    except httpx.HTTPError as exc:
        raise SCJudgmentError(
            f"Supreme Court PDF download failed: {exc}"
        ) from exc


def save_sc_judgment_records(records, session_factory=None) -> dict:
    if session_factory is None:
        from database import SessionLocal
        session_factory = SessionLocal

    from models.judgment import Judgment

    session = session_factory()
    inserted = 0
    skipped = 0

    try:
        for record in records:
            if not _is_official_sc_url(record.source_url, pdf=True):
                raise SCJudgmentError("Rejected non-official PDF URL.")

            existing = (
                session.query(Judgment)
                .filter(Judgment.source_url == record.source_url)
                .first()
            )
            if existing:
                skipped += 1
                continue

            parsed_date = None
            if record.decision_date:
                for fmt in ("%d-%m-%Y", "%Y-%m-%d"):
                    try:
                        parsed_date = datetime.strptime(
                            record.decision_date.strip(), fmt
                        ).date()
                        break
                    except ValueError:
                        continue

            session.add(
                Judgment(
                    title=record.title[:500],
                    case_number=record.case_number,
                    court=record.court,
                    source_url=record.source_url,
                    source_name=record.source_name,
                    citation=record.citation or None,
                    decision_date=parsed_date,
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


def update_sc_judgment_text(
    source_url: str,
    judgment_text: str,
    session_factory=None,
) -> bool:
    if not _is_official_sc_url(source_url, pdf=True):
        raise SCJudgmentError("Untrusted Supreme Court source URL.")

    if not isinstance(judgment_text, str) or len(judgment_text.strip()) < 100:
        raise SCJudgmentError("Judgment text is missing or too short.")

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
                Judgment.source_name == "Supreme Court of Pakistan",
            )
            .first()
        )
        if judgment is None:
            return False

        normalized = judgment_text.strip()
        content_hash = hashlib.sha256(
            normalized.encode("utf-8")
        ).hexdigest()

        duplicate = (
            session.query(Judgment)
            .filter(
                Judgment.content_hash == content_hash,
                Judgment.id != judgment.id,
            )
            .first()
        )
        if duplicate:
            judgment.retrieval_status = "duplicate"
            judgment.retrieval_error = (
                f"Same document content as judgment ID {duplicate.id}"
            )
            session.commit()
            return False

        judgment.judgment_text = normalized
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

