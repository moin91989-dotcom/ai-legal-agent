import hashlib
import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import urljoin, urlparse, parse_qs

import httpx
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader


FSC_HOST = "www.federalshariatcourt.gov.pk"
FSC_BASE = f"https://{FSC_HOST}/"
SHARIAT_URL = FSC_BASE + "shariatjudgment2.2.php"
CRIMINAL_URL = FSC_BASE + "criminaljudgments.html"
CRIMINAL_API_URL = FSC_BASE + "judgments_api.php"

MAX_HTML_SIZE = 25 * 1024 * 1024
MAX_PDF_SIZE = 25 * 1024 * 1024
MAX_ATTEMPTS = 3


class FSCJudgmentError(Exception):
    pass


@dataclass
class FSCJudgmentRecord:
    case_number: str
    title: str
    source_url: str
    citation: str = ""
    decision_date: str = ""
    judges: str = ""
    bench: str = ""
    subject: str = ""
    law_challenged: str = ""
    remarks: str = ""
    category: str = ""
    court: str = "Federal Shariat Court"
    source_name: str = "Federal Shariat Court"


def _clean(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _is_official_fsc_url(url, document_type=None):
    try:
        parsed = urlparse(url)

        if (
            parsed.scheme != "https"
            or parsed.hostname != FSC_HOST
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
        ):
            return False

        path = re.sub(r"/{2,}", "/", parsed.path)

        if document_type == "shariat":
            if path != "/shariatjudgment2.2.php":
                return False
            params = parse_qs(parsed.query)
            values = params.get("view", [])
            return len(values) == 1 and values[0].isdigit()

        if document_type == "criminal":
            return (
                path.startswith("/Judgments/")
                and path.lower().endswith(".pdf")
                and len(path) > len("/Judgments/.pdf")
                and not any(part in (".", "..") for part in path.split("/"))
            )

        return path in (
            "/shariatjudgment2.2.php",
            "/judgments_api.php",
            "/criminaljudgments.html",
        )

    except (ValueError, TypeError):
        return False


def _is_official_document_url(url):
    return (
        _is_official_fsc_url(url, "shariat")
        or _is_official_fsc_url(url, "criminal")
    )


def parse_fsc_shariat_listing(html):
    if not isinstance(html, str) or not html.strip():
        raise FSCJudgmentError("Empty FSC Shariat listing.")

    soup = BeautifulSoup(html, "html.parser")
    records = []
    seen = set()

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue

        headers = [
            _clean(cell.get_text(" ", strip=True)).lower()
            for cell in rows[0].find_all(["th", "td"])
        ]

        if not any("sh.p" in h or "ref. no" in h for h in headers):
            continue

        for row in rows[1:]:
            cells = row.find_all("td")
            if len(cells) < 9:
                continue

            case_number = _clean(cells[1].get_text(" ", strip=True))
            title = _clean(cells[2].get_text(" ", strip=True))
            citation = _clean(cells[3].get_text(" ", strip=True))
            decision_date = _clean(cells[4].get_text(" ", strip=True))
            judge = _clean(cells[5].get_text(" ", strip=True))
            law = _clean(cells[6].get_text(" ", strip=True))
            remarks = _clean(cells[7].get_text(" ", strip=True))

            link = cells[8].find("a", href=True)
            if not link:
                continue

            href = link["href"].strip()
            parsed_href = urlparse(href)
            params = parse_qs(parsed_href.query)
            view_ids = params.get("view", [])

            if len(view_ids) != 1 or not view_ids[0].isdigit():
                download_ids = params.get("download", [])
                if len(download_ids) != 1 or not download_ids[0].isdigit():
                    continue
                view_id = download_ids[0]
            else:
                view_id = view_ids[0]

            source_url = f"{SHARIAT_URL}?view={view_id}"

            if not _is_official_fsc_url(source_url, "shariat"):
                continue

            if source_url in seen:
                continue
            seen.add(source_url)

            if not case_number or not title:
                continue

            records.append(
                FSCJudgmentRecord(
                    case_number=case_number,
                    title=title,
                    source_url=source_url,
                    citation=citation,
                    decision_date=decision_date,
                    judges=judge,
                    bench=judge,
                    law_challenged=law,
                    remarks=remarks,
                    category="Shariat Petition",
                )
            )

        break

    if not records:
        raise FSCJudgmentError(
            "No FSC Shariat records found; listing structure may have changed."
        )

    return records


def parse_fsc_criminal_response(response_data):
    if isinstance(response_data, str):
        try:
            response_data = json.loads(response_data)
        except json.JSONDecodeError as exc:
            raise FSCJudgmentError("Invalid FSC criminal JSON.") from exc

    if not isinstance(response_data, dict):
        raise FSCJudgmentError("Invalid FSC criminal response.")

    rows = response_data.get("rows")
    if not isinstance(rows, list):
        raise FSCJudgmentError("FSC criminal response has no rows array.")

    records = []
    seen = set()

    for row in rows:
        if not isinstance(row, dict):
            continue

        case_number = _clean(row.get("casejno"))
        title = _clean(row.get("pn"))
        relative_url = _clean(row.get("judgement"))

        if not case_number or not title or not relative_url:
            continue

        source_url = urljoin(FSC_BASE, relative_url)

        if not _is_official_fsc_url(source_url, "criminal"):
            continue

        if source_url in seen:
            continue
        seen.add(source_url)

        judge = _clean(row.get("decidedby"))
        records.append(
            FSCJudgmentRecord(
                case_number=case_number,
                title=title,
                source_url=source_url,
                citation=_clean(row.get("citation")),
                decision_date=_clean(row.get("doj")),
                judges=judge,
                bench=judge,
                subject=_clean(row.get("subject")),
                law_challenged=_clean(row.get("sent")),
                category="Criminal Judgment",
            )
        )

    return records


def fetch_fsc_shariat_records():
    try:
        response = requests.get(
            SHARIAT_URL,
            timeout=60,
            verify=True,
            headers={"User-Agent": "LegalResearchAgent/1.0"},
        )
        response.raise_for_status()

        if not _is_official_fsc_url(str(response.url)):
            raise FSCJudgmentError("Unexpected FSC Shariat response URL.")

        if len(response.content) > MAX_HTML_SIZE:
            raise FSCJudgmentError("FSC Shariat listing exceeds size limit.")

        if "html" not in response.headers.get("content-type", "").lower():
            raise FSCJudgmentError("FSC Shariat response is not HTML.")

        return parse_fsc_shariat_listing(response.text)

    except FSCJudgmentError:
        raise
    except requests.RequestException as exc:
        raise FSCJudgmentError(f"FSC Shariat request failed: {exc}") from exc


def fetch_fsc_criminal_records(
    case_number="",
    party_name="",
    judge_name="",
    subject="",
    citation="",
    year="",
):
    data = {
        "category": "criminal",
        "casejno": case_number,
        "pn": party_name,
        "judgename": judge_name,
        "subject": subject,
        "citation": citation,
        "yearj": str(year) if year else "",
    }

    try:
        response = requests.post(
            CRIMINAL_API_URL,
            data=data,
            timeout=60,
            verify=True,
            headers={
                "User-Agent": "LegalResearchAgent/1.0",
                "Referer": CRIMINAL_URL,
                "Origin": f"https://{FSC_HOST}",
                "Accept": "application/json",
            },
        )
        response.raise_for_status()

        if not _is_official_fsc_url(str(response.url)):
            raise FSCJudgmentError("Unexpected FSC criminal API URL.")

        if len(response.content) > MAX_HTML_SIZE:
            raise FSCJudgmentError("FSC criminal response exceeds size limit.")

        if "json" not in response.headers.get("content-type", "").lower():
            raise FSCJudgmentError("FSC criminal response is not JSON.")

        return parse_fsc_criminal_response(response.json())

    except FSCJudgmentError:
        raise
    except (requests.RequestException, ValueError) as exc:
        raise FSCJudgmentError(f"FSC criminal API request failed: {exc}") from exc


def fetch_fsc_judgment_document_text(source_url):
    if not _is_official_document_url(source_url):
        raise FSCJudgmentError("Untrusted FSC judgment document URL.")

    try:
        with httpx.Client(
            timeout=60,
            follow_redirects=True,
            verify=True,
            headers={"User-Agent": "LegalResearchAgent/1.0"},
        ) as client:
            response = client.get(source_url)
            response.raise_for_status()

        if not _is_official_document_url(str(response.url)):
            raise FSCJudgmentError("FSC PDF redirected outside approved document URLs.")

        content = response.content
        content_type = response.headers.get("content-type", "").lower()

        if len(content) > MAX_PDF_SIZE:
            raise FSCJudgmentError("FSC judgment exceeds 25 MB limit.")

        if not content.startswith(b"%PDF"):
            raise FSCJudgmentError("FSC response is not a valid PDF.")

        if "application/pdf" not in content_type:
            raise FSCJudgmentError(f"Unexpected FSC content type: {content_type}")

        reader = PdfReader(BytesIO(content))

        if reader.is_encrypted:
            raise FSCJudgmentError("FSC judgment PDF is encrypted.")

        extracted = "\n\n".join(
            page.extract_text() or "" for page in reader.pages
        ).strip()

        if len(extracted) < 100:
            raise FSCJudgmentError("Insufficient FSC judgment text extracted.")

        return extracted

    except FSCJudgmentError:
        raise
    except httpx.HTTPError as exc:
        raise FSCJudgmentError(f"FSC PDF download failed: {exc}") from exc


def save_fsc_judgment_records(records, session_factory=None):
    if session_factory is None:
        from database import SessionLocal
        session_factory = SessionLocal

    from models.judgment import Judgment

    session = session_factory()
    inserted = 0
    skipped = 0

    try:
        for record in records:
            if not _is_official_document_url(record.source_url):
                raise FSCJudgmentError("Rejected non-official FSC document URL.")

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
                for fmt in (
                    "%d-%m-%Y", "%d-%m-%y", "%d %b %Y",
                    "%d %B %Y", "%Y-%m-%d", "%d %b, %Y",
                ):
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
                    bench=record.bench or None,
                    judges=record.judges or None,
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


def update_fsc_judgment_text(source_url, judgment_text, session_factory=None):
    if not _is_official_document_url(source_url):
        raise FSCJudgmentError("Untrusted FSC judgment source URL.")

    if not isinstance(judgment_text, str) or len(judgment_text.strip()) < 100:
        raise FSCJudgmentError("Judgment text is missing or too short.")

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
                Judgment.source_name == "Federal Shariat Court",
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


def download_fsc_judgments_batch(limit=5, retry_failed=False):
    from database import SessionLocal
    from models.judgment import Judgment

    if not isinstance(limit, int) or not 1 <= limit <= 25:
        raise ValueError("Batch limit must be between 1 and 25.")

    if not isinstance(retry_failed, bool):
        raise ValueError("retry_failed must be a boolean.")

    session = SessionLocal()
    try:
        query = session.query(Judgment).filter(
            Judgment.source_name == "Federal Shariat Court",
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
            query = query.filter(Judgment.retrieval_status == "pending")

        targets = [
            (r.id, r.source_url)
            for r in query.order_by(Judgment.id.asc()).limit(limit).all()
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
            if record is None or record.retrieval_attempts >= MAX_ATTEMPTS:
                continue
            record.retrieval_attempts += 1
            attempt_session.commit()
        except Exception:
            attempt_session.rollback()
            raise
        finally:
            attempt_session.close()

        try:
            document_text = fetch_fsc_judgment_document_text(source_url)
            if update_fsc_judgment_text(source_url, document_text):
                result["downloaded"] += 1
            else:
                result["duplicates"] += 1

        except Exception as exc:
            message = str(exc)[:4000]
            result["failed"] += 1
            result["errors"].append({
                "judgment_id": record_id,
                "error": message,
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
                    record.retrieval_error = message
                    error_session.commit()
            except Exception:
                error_session.rollback()
                raise
            finally:
                error_session.close()

        if index < len(targets) - 1:
            time.sleep(1)

    return result
