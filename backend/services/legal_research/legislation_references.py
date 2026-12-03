import re


_PROVISION_LIST_PATTERN = re.compile(
    r"\b(?P<kind>articles?|sections?)\s+"
    r"(?P<numbers>"
    r"\d{1,3}[A-Z]{0,2}(?:\s*\(\s*\d+[A-Z]?\s*\))?"
    r"(?:\s*(?:,|and|&)\s*"
    r"\d{1,3}[A-Z]{0,2}(?:\s*\(\s*\d+[A-Z]?\s*\))?)*"
    r")",
    re.IGNORECASE,
)

_PROVISION_TOKEN_PATTERN = re.compile(
    r"(?P<number>\d{1,3}[A-Z]{0,2})"
    r"(?:\s*\(\s*(?P<subsection>\d+[A-Z]?)\s*\))?",
    re.IGNORECASE,
)


def extract_provision_references(text: str) -> list[dict]:
    """Extract explicitly mentioned statutory sections and articles."""
    if not isinstance(text, str) or not text.strip():
        return []

    references = []
    seen = set()

    for match in _PROVISION_LIST_PATTERN.finditer(text):
        provision_type = (
            "article"
            if match.group("kind").lower().startswith("article")
            else "section"
        )

        for token in _PROVISION_TOKEN_PATTERN.finditer(match.group("numbers")):
            number = token.group("number").upper()
            subsection = token.group("subsection")
            subsection = subsection.upper() if subsection else None

            key = (provision_type, number, subsection)
            if key in seen:
                continue

            seen.add(key)
            references.append(
                {
                    "provision_type": provision_type,
                    "provision_number": number,
                    "subsection": subsection,
                }
            )

    return references

def build_legislation_references(
    case_text: str,
    issues: list[dict],
) -> list[dict]:
    """Group explicitly referenced provisions by an explicitly named law."""
    context = case_text if isinstance(case_text, str) else ""
    context = context.casefold()

    income_tax_names = (
        "income tax ordinance",
        "income-tax ordinance",
    )
    constitution_names = (
        "constitution of pakistan",
        "constitution of the islamic republic of pakistan",
    )

    has_income_tax = any(name in context for name in income_tax_names)
    has_constitution = any(name in context for name in constitution_names)

    grouped = {}

    for issue in issues:
        if not isinstance(issue, dict):
            continue

        issue_id = issue.get("id")
        issue_text = " ".join(
            value
            for value in (
                issue.get("issue_question"),
                issue.get("description"),
                issue.get("title"),
            )
            if isinstance(value, str)
        )

        for reference in extract_provision_references(issue_text):
            provision_type = reference["provision_type"]

            if provision_type == "section" and has_income_tax:
                law_name = "Income Tax Ordinance, 2001"
                search_query = "Income Tax Ordinance 2001"
            elif provision_type == "article" and has_constitution:
                law_name = "Constitution of Pakistan"
                search_query = "Constitution of Pakistan"
            else:
                continue

            if law_name not in grouped:
                grouped[law_name] = {
                    "law_name": law_name,
                    "search_query": search_query,
                    "references": [],
                }

            item = {
                "legal_issue_id": issue_id,
                "provision_type": provision_type,
                "provision_number": reference["provision_number"],
                "subsection": reference["subsection"],
            }

            if item not in grouped[law_name]["references"]:
                grouped[law_name]["references"].append(item)

    # Case-level provisions are retained without assigning them to an
    # individual issue when the case description lists them collectively.
    if has_constitution:
        for reference in extract_provision_references(case_text):
            if reference["provision_type"] != "article":
                continue

            law_name = "Constitution of Pakistan"
            if law_name not in grouped:
                grouped[law_name] = {
                    "law_name": law_name,
                    "search_query": "Constitution of Pakistan",
                    "references": [],
                }

            item = {
                "legal_issue_id": None,
                "provision_type": "article",
                "provision_number": reference["provision_number"],
                "subsection": reference["subsection"],
            }

            if item not in grouped[law_name]["references"]:
                grouped[law_name]["references"].append(item)

    return list(grouped.values())


def verify_legislation_document(
    first_page_text: str,
    expected_law_name: str,
) -> bool:
    """Verify a downloaded PDF using its first-page legislation title."""
    if not isinstance(first_page_text, str) or not first_page_text.strip():
        return False

    if not isinstance(expected_law_name, str):
        return False

    normalized_text = re.sub(
        r"[^a-z0-9]+",
        " ",
        first_page_text.casefold(),
    )
    normalized_text = " ".join(normalized_text.split())

    law_name = expected_law_name.casefold()

    if "income tax ordinance" in law_name:
        return "income tax ordinance" in normalized_text

    if "constitution" in law_name and "pakistan" in law_name:
        return (
            "constitution of the islamic republic of pakistan"
            in normalized_text
            or "constitution of pakistan" in normalized_text
        )

    return False
