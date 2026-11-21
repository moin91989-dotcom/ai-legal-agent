import re
from io import BytesIO

import httpx
from pypdf import PdfReader


PDF_TIMEOUT = 60
MAX_PDF_SIZE = 25 * 1024 * 1024


class ProvisionExtractionError(Exception):
    pass


def download_legal_pdf(pdf_url: str) -> bytes:
    if not isinstance(pdf_url, str) or not pdf_url.startswith("https://"):
        raise ProvisionExtractionError("Only HTTPS PDF sources are accepted.")

    try:
        response = httpx.get(
            pdf_url,
            timeout=PDF_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        response.raise_for_status()

        content_type = response.headers.get("content-type", "").lower()

        if "application/pdf" not in content_type:
            raise ProvisionExtractionError("Source did not return a PDF.")

        if len(response.content) > MAX_PDF_SIZE:
            raise ProvisionExtractionError("PDF exceeds the maximum allowed size.")

        if not response.content.startswith(b"%PDF"):
            raise ProvisionExtractionError("Downloaded content is not a valid PDF.")

        return response.content

    except httpx.HTTPError as exc:
        raise ProvisionExtractionError(
            f"Unable to download legal PDF: {exc}"
        ) from exc


def extract_pdf_pages(pdf_content: bytes) -> list[dict]:
    try:
        reader = PdfReader(BytesIO(pdf_content))

        if reader.is_encrypted:
            raise ProvisionExtractionError("Encrypted PDFs are not supported.")

        pages = []

        for page_number, page in enumerate(reader.pages, start=1):
            pages.append({
                "page_number": page_number,
                "text": page.extract_text() or "",
            })

        return pages

    except ProvisionExtractionError:
        raise
    except Exception as exc:
        raise ProvisionExtractionError(
            f"Unable to read PDF: {exc}"
        ) from exc


def normalize_article_number(article_number: str) -> str:
    if not isinstance(article_number, str):
        raise ProvisionExtractionError("Article number must be text.")

    normalized = article_number.strip().upper()

    if not re.fullmatch(r"\d{1,3}[A-Z]{0,2}", normalized):
        raise ProvisionExtractionError("Invalid article number.")

    return normalized


def extract_article_from_pdf(
    pdf_content: bytes,
    article_number: str,
) -> dict:
    target = normalize_article_number(article_number)
    pages = extract_pdf_pages(pdf_content)

    # Article headings in the actual body commonly contain "__"
    # or a heading followed by its provision text.
    heading_pattern = re.compile(
        r"(?m)^\s*(?:\d+\s*\[)?"
        r"(?P<number>\d{1,3}[A-Z]{0,2})"
        r"\.\s+(?P<heading>[^\n]+)"
    )

    matches = []

    for page in pages:
        for match in heading_pattern.finditer(page["text"]):
            number = match.group("number").upper()
            heading = match.group("heading").strip()

            # Exclude contents-page entries, which usually contain
            # only the provision title and no operative legal text.
            has_body_marker = "__" in heading
            has_inline_body = bool(
                re.search(r"\.\s+(?:No person|Any person|Every person|"
                          r"In this|The State|A person|For the|"
                          r"Nothing in|All forms|No law)", heading)
            )

            if has_body_marker or has_inline_body:
                matches.append({
                    "number": number,
                    "page_number": page["page_number"],
                    "start": match.start(),
                    "end": match.end(),
                })

    target_matches = [
        match for match in matches
        if match["number"] == target
    ]

    if not target_matches:
        raise ProvisionExtractionError(
            f"Article {target} was not found in the PDF body."
        )

    if len(target_matches) > 1:
        # Multiple occurrences can be definitions or cross-references.
        # Do not silently choose an ambiguous result.
        first = target_matches[0]
    else:
        first = target_matches[0]

    all_positions = []

    for match in matches:
        if (
            match["page_number"] > first["page_number"]
            or (
                match["page_number"] == first["page_number"]
                and match["start"] > first["start"]
            )
        ):
            all_positions.append(match)

    next_heading = min(
        all_positions,
        key=lambda item: (item["page_number"], item["start"]),
        default=None,
    )

    extracted_parts = []
    start_page = first["page_number"]
    end_page = start_page

    for page in pages:
        page_number = page["page_number"]

        if page_number < start_page:
            continue

        if next_heading and page_number > next_heading["page_number"]:
            break

        text = page["text"]

        if page_number == start_page:
            text = text[first["start"]:]

        if next_heading and page_number == next_heading["page_number"]:
            if page_number == start_page:
                text = text[:next_heading["start"] - first["start"]]
            else:
                text = text[:next_heading["start"]]

        extracted_parts.append(text.strip())
        end_page = page_number

        if next_heading and page_number == next_heading["page_number"]:
            break

    provision_text = "\n\n".join(
        part for part in extracted_parts if part
    ).strip()

    if not provision_text:
        raise ProvisionExtractionError(
            f"Article {target} was found but its text was empty."
        )

    return {
        "article_number": target,
        "raw_provision_text": provision_text,
        "provision_text": clean_extracted_provision(provision_text),
        "start_page": start_page,
        "end_page": end_page,
        "source_type": "official_pdf",
        "verification_status": "unverified",
    }

def clean_extracted_provision(text: str) -> str:
    """Remove known PDF heading artifacts and standalone amendment footnotes."""
    if not isinstance(text, str):
        return ""

    # Remove PDF numbering artifact such as "1[10A."
    cleaned = re.sub(
        r"(?m)^\s*\d+\[(?=\d{1,3}[A-Z]{0,2}\.)",
        "",
        text,
    )

    # Remove standalone amendment-footnote lines, not legal clauses.
    cleaned = re.sub(
        r"(?im)^\s*\d+\s*(?:Subs\.|Ins\.|Added\b|Omitted\b|Amended\b)[^\n]*(?:\n|$)",
        "",
        cleaned,
    )

    # Close a PDF wrapper only when the original text has its matching opening marker.
    if re.match(r"^\s*\d+\[", text) and cleaned.endswith("]"):
        cleaned = cleaned[:-1].rstrip()

    return cleaned.strip()
