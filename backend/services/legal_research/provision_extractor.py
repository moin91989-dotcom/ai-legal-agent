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


def normalize_provision_number(provision_number: str) -> str:
    if not isinstance(provision_number, str):
        raise ProvisionExtractionError("Provision number must be text.")

    normalized = provision_number.strip().upper()

    if not re.fullmatch(r"\d{1,3}[A-Z]{0,2}", normalized):
        raise ProvisionExtractionError("Invalid provision number.")

    return normalized


def normalize_article_number(article_number: str) -> str:
    """Backward-compatible Article number normalizer."""
    return normalize_provision_number(article_number)


def extract_provision_from_pdf(
    pdf_content: bytes,
    provision_type: str,
    provision_number: str,
    subsection: str | None = None,
) -> dict:
    kind = provision_type.strip().lower() if isinstance(provision_type, str) else ""

    if kind not in ("article", "section"):
        raise ProvisionExtractionError(
            "Provision type must be 'article' or 'section'."
        )

    target = normalize_provision_number(provision_number)
    pages = extract_pdf_pages(pdf_content)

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

            remaining_text = page["text"][match.end():]
            next_line = next(
                (
                    line.strip()
                    for line in remaining_text.splitlines()
                    if line.strip()
                ),
                "",
            )

            heading_context = f"{heading} {next_line}"

            has_valid_title = bool(
                re.match(r"[A-Za-z]", heading)
            )

            has_body_marker = "__" in heading_context

            has_subsection_heading = bool(
                has_valid_title
                and re.search(
                    r"\(\s*\d+[A-Z]*\s*\)",
                    heading_context,
                    re.IGNORECASE,
                )
            )

            has_inline_body = bool(
                has_valid_title
                and re.search(
                    r"(?:[.!?]\s*[\u2014\u2013-]?\s*|[\u2014\u2013-]\s*)"
                    r"(?:\(\s*\d+[A-Za-z]?\s*\)\s*)?"
                    r"(?:Where\b|Subject\s+to\b|"
                    r"For\s+the\s+purpose\b|"
                    r"No\s+person\b|Any\s+person\b|"
                    r"Every\s+person\b|Every\s+citizen\b|"
                    r"In\s+this\b|The\s+State\b|"
                    r"A\s+person\b|Nothing\s+in\b|"
                    r"All\s+forms\b|No\s+law\b)",
                    heading_context,
                    re.IGNORECASE,
                )
            )

            if has_body_marker or has_inline_body or has_subsection_heading:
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
            f"{kind.title()} {target} was not found in the PDF body."
        )

    first = target_matches[0]

    later_positions = [
        match for match in matches
        if (
            match["page_number"] > first["page_number"]
            or (
                match["page_number"] == first["page_number"]
                and match["start"] > first["start"]
            )
        )
    ]

    next_heading = min(
        later_positions,
        key=lambda item: (item["page_number"], item["start"]),
        default=None,
    )

    extracted_parts = []
    extracted_page_parts = []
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
        extracted_page_parts.append({
            "page_number": page_number,
            "text": text,
        })
        end_page = page_number

        if next_heading and page_number == next_heading["page_number"]:
            break

    provision_text = "\n\n".join(
        part for part in extracted_parts if part
    ).strip()

    if subsection is not None:
        if not isinstance(subsection, str) or not re.fullmatch(
            r"\d+[A-Z]?", subsection.strip(), re.IGNORECASE
        ):
            raise ProvisionExtractionError("Invalid subsection number.")

        subsection_target = subsection.strip().upper()

        subsection_pattern = re.compile(
            r"(?m)^[ \t]*(?:\d+\s*\[\s*)?\(\s*"
            + re.escape(subsection_target)
            + r"\s*\)",
            re.IGNORECASE,
        )

        combined_text = "\n\n".join(
            part["text"] for part in extracted_page_parts
        )
        subsection_match = subsection_pattern.search(combined_text)

        if not subsection_match:
            raise ProvisionExtractionError(
                f"{kind.title()} {target}({subsection_target}) was not found."
            )

        next_subsection_pattern = re.compile(
            r"(?m)^[ \t]*(?:\d+\s*\[\s*)?\(\s*\d+[A-Z]?\s*\)",
            re.IGNORECASE,
        )
        next_provision_pattern = re.compile(
            r"(?m)^[ \t]*(?:\d+\s*\[\s*)?\d{1,3}[A-Z]{0,2}\.\s+[A-Z]",
            re.IGNORECASE,
        )
        footnote_pattern = re.compile(
            r"(?im)^[ \t]*\d+\s*\[?\s*"
            r"(?:Added\b|Inserted\b|Ins\.(?=\s|$)|Subs\.(?=\s|$)|"
            r"Substituted\b|Omitted\b|Amended\b|"
            r"Provisos?\s+substituted\b|The words\b|Words\b)"
        )

        remaining_start = subsection_match.start()
        page_texts = []
        combined_offset = 0

        for page_part in extracted_page_parts:
            page_text = page_part["text"]
            page_end = combined_offset + len(page_text)

            if page_end <= remaining_start:
                combined_offset = page_end + 2
                continue

            local_start = max(0, remaining_start - combined_offset)
            page_text = page_text[local_start:]

            search_from = 0
            if combined_offset <= remaining_start < page_end:
                search_from = max(
                    0,
                    subsection_match.end() - (combined_offset + local_start),
                )

            next_subsection = next_subsection_pattern.search(
                page_text, search_from
            )
            next_provision = next_provision_pattern.search(page_text)
            footnote = footnote_pattern.search(page_text)

            legal_boundaries = [
                match.start()
                for match in (next_subsection, next_provision)
                if match is not None
            ]

            if legal_boundaries:
                page_text = page_text[:min(legal_boundaries)]
                stop_extraction = True
            else:
                stop_extraction = False

            if footnote and (
                not legal_boundaries or footnote.start() < min(legal_boundaries)
            ):
                page_text = page_text[:footnote.start()]

            if page_text.strip():
                page_texts.append(page_text.strip())
                end_page = page_part["page_number"]

            if stop_extraction:
                break

            combined_offset = page_end + 2

        provision_text = "\n\n".join(page_texts).strip()

        start_page = next(
            (
                part["page_number"]
                for part in extracted_page_parts
                if part["page_number"] >= first["page_number"]
                and subsection_pattern.search(part["text"])
            ),
            start_page,
        )

    if not provision_text:
        raise ProvisionExtractionError(
            f"{kind.title()} {target} was found but its text was empty."
        )

    return {
        "provision_type": kind,
        "provision_number": target,
        "raw_provision_text": provision_text,
        "provision_text": clean_extracted_provision(provision_text),
        "start_page": start_page,
        "end_page": end_page,
        "source_type": "official_pdf",
        "verification_status": "unverified",
    }


def extract_article_from_pdf(
    pdf_content: bytes,
    article_number: str,
) -> dict:
    """Backward-compatible wrapper for existing Article extraction."""
    result = extract_provision_from_pdf(
        pdf_content,
        "article",
        article_number,
    )
    result["article_number"] = result["provision_number"]
    return result



def clean_extracted_provision(text: str) -> str:
    """Remove amendment footnote blocks without deleting current legal text."""
    if not isinstance(text, str):
        return ""

    lines = text.splitlines()
    output = []
    i = 0

    footnote_start = re.compile(
        r"^\s*\d+\s*\[?\s*"
        r"(?:Added\b|Inserted\b|Ins\.(?=\s|$)|Subs\.(?=\s|$)|"
        r"Substituted\b|Omitted\b|Amended\b|"
        r"Provisos?\s+substituted\b|The words\b|Words\b|"
        r"The word\b|The expression\b|Expressions\b|"
        r"Full stop\b|Sub[- ]section\b|"
        r"The said sub-section\b|Clause\b)",
        re.IGNORECASE,
    )

    subsection_start = re.compile(
        r"^\s*\d*\s*\[\s*\(\s*\d+[A-Z]*\s*\)"
        r"|^\s*\(\s*\d+[A-Z]*\s*\)",
        re.IGNORECASE,
    )

    commencement_note_start = re.compile(
        r"^\s*\d+\s*\[?\s*The provisions of the Constitution\b",
        re.IGNORECASE,
    )

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if commencement_note_start.match(line):
            i += 1
            while i < len(lines) and not re.match(
                r"^\([a-z]\)\s+", lines[i].strip()
            ):
                i += 1
            continue

        if footnote_start.match(line):
            # Special case: the 2025 substituted provisos contain an old
            # quoted version followed by the current proviso text.
            lookahead = "\n".join(lines[i:i + 12])
            if re.search(
                r"Provisos?\s+substituted.*read\s+as\s+follows",
                lookahead,
                re.IGNORECASE | re.DOTALL,
            ):
                i += 1
                while i < len(lines):
                    end_of_quote = bool(re.search(
                        r"\]?\s*$",
                        lines[i].strip(),
                    ))
                    i += 1
                    if end_of_quote:
                        break
                continue

            # Other amendment notes continue until the next real subsection.
            i += 1
            while i < len(lines):
                continuation = lines[i].strip()

                if subsection_start.match(lines[i]):
                    break

                # Preserve genuine legal text that may not have a subsection heading.
                if re.match(
                    r"^(?:Clause\s+\(\d+\)|No person\b|Provided further\b)",
                    continuation,
                    re.IGNORECASE,
                ):
                    break

                i += 1
            continue

        if re.match(r"^\s*Chapter\b", line, re.IGNORECASE):
            i += 1
            continue

        if re.match(r"^\s*Page\s+\d+\s+of\s+\d+\s*$", line, re.IGNORECASE):
            i += 1
            continue

        if re.match(r"^\s*\d{1,4}\s*$", line):
            i += 1
            continue

        output.append(line)
        i += 1

    cleaned = "\n".join(output)

    cleaned = re.sub(
        r"(?m)^\s*\d+\[(?=\d{1,3}[A-Z]{0,2}\.)",
        "",
        cleaned,
    )

    if re.match(r"^\s*\d+\[", text) and cleaned.rstrip().endswith("]"):
        cleaned = cleaned.rstrip()[:-1].rstrip()

    return cleaned.strip()

