import hashlib
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from io import BytesIO
from urllib.parse import urljoin, urlparse

import httpx
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader


PHC_HOST = "peshawarhighcourt.gov.pk"
PHC_SEARCH_URL = "https://peshawarhighcourt.gov.pk/PHCCMS/reportedJudgments.php"
PHC_SEARCH_ACTION = PHC_SEARCH_URL + "?action=search"
MAX_HTML_SIZE = 25 * 1024 * 1024
MAX_PDF_SIZE = 25 * 1024 * 1024
MAX_ATTEMPTS = 3


class PHCJudgmentError(Exception):
    pass


@dataclass
class PHCJudgmentRecord:
    case_number: str
    title: str
    remarks: str
    citation: str
    other_citation: str
    decision_date: str
    category: str
    source_url: str
    court: str = "Peshawar High Court"
    source_name: str = "Peshawar High Court"


def _is_official_phc_url(url: str, pdf: bool = False) -> bool:
    try:
        parsed = urlparse(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname != PHC_HOST
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
        ):
            return False

        normalized_path = re.sub(r"/{2,}", "/", parsed.path)
        if pdf and not normalized_path.startswith("/PHCCMS/judgments/"):
            return False

        return True
    except (ValueError, TypeError):
        return False


def parse_phc_judgment_listing(html: str):
    if not isinstance(html, str) or not html.strip():
        raise PHCJudgmentError("Empty PHC listing response.")

    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", id="employee_list")

    if not table:
        raise PHCJudgmentError("PHC judgment results table not found.")

    records = []
    seen = set()

    for row in table.find_all("tr"):
        cells = row.find_all("td")
        if len(cells) < 9:
            continue

        case_text = cells[1].get_text(" ", strip=True)
        remarks = cells[2].get_text(" ", strip=True)
        other_citation = cells[3].get_text(" ", strip=True)
        citation = cells[4].get_text(" ", strip=True)
        decision_date = cells[5].get_text(" ", strip=True)
        category = cells[7].get_text(" ", strip=True)

        link = cells[8].find("a", href=True)
        if not link:
            continue

        pdf_url = urljoin(PHC_SEARCH_URL, link["href"])

        if not _is_official_phc_url(pdf_url, pdf=True):
            continue

        if pdf_url in seen:
            continue
        seen.add(pdf_url)

        case_match = re.search(
            r"((?:C\.R|W\.P|Cr\.A|Eh\. Cr\.A|Crl\. A|F\.A|R\.S\.A|"
            "Civil Revision|Criminal Appeal)[^\\n]*?)\\s+(?:Vs|Vs\\.)\\s+",
            case_text,
            re.IGNORECASE,
        )

        case_number = case_text.strip()
        title = case_text.strip()

        records.append(
            PHCJudgmentRecord(
                case_number=case_number,
                title=title,
                remarks=remarks,
                citation=citation,
                other_citation=other_citation,
                decision_date=decision_date,
                category=category,
                source_url=pdf_url,
            )
        )

    return records


def fetch_phc_judgment_listing(
    year: int,
    judge: str = "",
    category: str = "",
    remarks: str = "",
):
    if not isinstance(year, int) or year < 2010 or year > 2100:
        raise PHCJudgmentError("Invalid judgment year.")

    data = {
        "year": str(year),
        "judge": judge,
        "category": category,
        "txtsearchbyremarks": remarks,
        "submit": "search",
    }

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
        "Referer": PHC_SEARCH_URL,
        "Origin": "https://peshawarhighcourt.gov.pk",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

    try:
        with requests.Session() as session:
            response = session.get(
                PHC_SEARCH_URL,
                headers=headers,
                timeout=60,
                verify=True,
            )
            response.raise_for_status()

            response = session.post(
                PHC_SEARCH_ACTION,
                data=data,
                headers=headers,
                timeout=60,
                verify=True,
            )
            response.raise_for_status()

            if not _is_official_phc_url(str(response.url)):
                raise PHCJudgmentError("Unexpected PHC response host.")

            if len(response.content) > MAX_HTML_SIZE:
                raise PHCJudgmentError("PHC listing exceeds size limit.")

            content_type = response.headers.get("content-type", "").lower()
            if "html" not in content_type:
                raise PHCJudgmentError("PHC response is not HTML.")

            return parse_phc_judgment_listing(response.text)

    except PHCJudgmentError:
        raise
    except (httpx.HTTPError, requests.RequestException) as exc:
        raise PHCJudgmentError(
            f"PHC listing request failed: {exc}"
        ) from exc



def save_phc_judgment_records(records, session_factory=None):
    if session_factory is None:
        from database import SessionLocal
        session_factory = SessionLocal

    from models.judgment import Judgment

    session = session_factory()
    inserted = 0
    skipped = 0

    try:
        for record in records:
            if not _is_official_phc_url(record.source_url, pdf=True):
                raise PHCJudgmentError("Rejected non-official PHC document URL.")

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
                    citation=record.citation,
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


def fetch_phc_judgment_document_text(source_url: str) -> str:
    """Download and extract text from an official PHC PDF."""
    if not _is_official_phc_url(source_url, pdf=True):
        raise PHCJudgmentError("Judgment URL is not an official PHC PDF URL.")

    headers = {
        "User-Agent": "LegalResearchAgent/1.0",
        "Referer": PHC_SEARCH_URL,
        "Origin": "https://peshawarhighcourt.gov.pk",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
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

        if not _is_official_phc_url(str(response.url), pdf=True):
            raise PHCJudgmentError(
                "PHC document redirected outside the official PDF path."
            )

        content = response.content
        content_type = response.headers.get("content-type", "").lower()

        if len(content) > MAX_PDF_SIZE:
            raise PHCJudgmentError("PHC judgment exceeds 25 MB limit.")

        if not content.startswith(b"%PDF"):
            raise PHCJudgmentError("PHC response is not a valid PDF.")

        if "application/pdf" not in content_type:
            raise PHCJudgmentError(
                f"Unexpected PHC document content type: {content_type}"
            )

        reader = PdfReader(BytesIO(content))

        if reader.is_encrypted:
            raise PHCJudgmentError("PHC judgment PDF is encrypted.")

        extracted = "\n\n".join(
            page.extract_text() or ""
            for page in reader.pages
        ).strip()

        if len(extracted) < 100:
            raise PHCJudgmentError(
                "Insufficient PHC judgment text extracted."
            )

        return extracted

    except (httpx.HTTPError, requests.RequestException) as exc:
        raise PHCJudgmentError(
            f"PHC judgment download failed: {exc}"
        ) from exc



def update_phc_judgment_text(
    source_url: str,
    judgment_text: str,
    session_factory=None,
) -> bool:
    if not _is_official_phc_url(source_url, pdf=True):
        raise PHCJudgmentError("Untrusted PHC judgment source URL.")

    if not isinstance(judgment_text, str) or len(judgment_text.strip()) < 100:
        raise PHCJudgmentError("Judgment text is missing or too short.")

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
                Judgment.source_name == "Peshawar High Court",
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



def download_phc_judgments_batch(
    limit: int = 5,
    retry_failed: bool = False,
) -> dict:
    """Download pending PHC judgments in controlled batches."""
    from database import SessionLocal
    from models.judgment import Judgment

    if not isinstance(limit, int) or limit < 1 or limit > 25:
        raise ValueError("Batch limit must be between 1 and 25.")

    if not isinstance(retry_failed, bool):
        raise ValueError("retry_failed must be a boolean.")

    session = SessionLocal()

    try:
        query = session.query(Judgment).filter(
            Judgment.source_name == "Peshawar High Court",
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
                continue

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
            judgment_text = fetch_phc_judgment_document_text(source_url)

            if update_phc_judgment_text(source_url, judgment_text):
                result["downloaded"] += 1
                print(
                    f"SUCCESS: PHC Judgment ID {record_id} "
                    f"({len(judgment_text)} characters)"
                )
            else:
                result["duplicates"] += 1
                print(f"DUPLICATE: PHC Judgment ID {record_id}")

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

            print(f"FAILED: PHC Judgment ID {record_id}: {error_message}")

        if index < len(targets) - 1:
            time.sleep(1)

    return result






