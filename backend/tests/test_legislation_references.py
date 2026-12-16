import pytest

from services.legal_research.legislation_references import (
    extract_provision_references,
)


def test_extract_single_section():
    assert extract_provision_references(
        "Whether section 111 applies to the disputed credits."
    ) == [
        {
            "provision_type": "section",
            "provision_number": "111",
            "subsection": None,
        }
    ]


def test_extract_multiple_sections_and_subsection():
    assert extract_provision_references(
        "Sections 111, 122(9) and 140 of the Income Tax Ordinance."
    ) == [
        {
            "provision_type": "section",
            "provision_number": "111",
            "subsection": None,
        },
        {
            "provision_type": "section",
            "provision_number": "122",
            "subsection": "9",
        },
        {
            "provision_type": "section",
            "provision_number": "140",
            "subsection": None,
        },
    ]


def test_extract_multiple_constitution_articles():
    assert extract_provision_references(
        "Articles 4, 10A, 18, 23, 24, 25 and 199."
    ) == [
        {
            "provision_type": "article",
            "provision_number": number,
            "subsection": None,
        }
        for number in ["4", "10A", "18", "23", "24", "25", "199"]
    ]


def test_extract_references_without_inventing_numbers():
    assert extract_provision_references(
        "The taxpayer was given a reasonable opportunity of hearing."
    ) == []


def test_duplicate_references_are_removed():
    assert extract_provision_references(
        "Section 122 applies. Section 122(9) also applies."
    ) == [
        {
            "provision_type": "section",
            "provision_number": "122",
            "subsection": None,
        },
        {
            "provision_type": "section",
            "provision_number": "122",
            "subsection": "9",
        },
    ]

from services.legal_research.legislation_references import (
    build_legislation_references,
)


def test_map_sections_and_articles_to_explicit_laws():
    result = build_legislation_references(
        case_text=(
            "Petition under the Constitution of Pakistan. "
            "Dispute concerns the Income Tax Ordinance, 2001."
        ),
        issues=[
            {
                "id": 7,
                "issue_question": "Whether section 111 and section 122(9) apply?",
                "description": "",
            },
            {
                "id": 8,
                "issue_question": "Whether Article 10A was violated?",
                "description": "",
            },
        ],
    )

    assert len(result) == 2

    income_tax = next(
        item for item in result
        if item["law_name"] == "Income Tax Ordinance, 2001"
    )
    constitution = next(
        item for item in result
        if item["law_name"] == "Constitution of Pakistan"
    )

    assert income_tax["search_query"] == "Income Tax Ordinance 2001"
    assert income_tax["references"] == [
        {
            "legal_issue_id": 7,
            "provision_type": "section",
            "provision_number": "111",
            "subsection": None,
        },
        {
            "legal_issue_id": 7,
            "provision_type": "section",
            "provision_number": "122",
            "subsection": "9",
        },
    ]

    assert constitution["search_query"] == "Constitution of Pakistan"
    assert constitution["references"] == [
        {
            "legal_issue_id": 8,
            "provision_type": "article",
            "provision_number": "10A",
            "subsection": None,
        }
    ]


def test_do_not_map_provisions_without_explicit_law_context():
    result = build_legislation_references(
        case_text="A dispute about an administrative decision.",
        issues=[
            {
                "id": 9,
                "issue_question": "Whether section 111 applies?",
                "description": "",
            }
        ],
    )

    assert result == []


def test_issue_description_references_are_included():
    result = build_legislation_references(
        case_text="Income Tax Ordinance, 2001",
        issues=[
            {
                "id": 10,
                "issue_question": "Whether the assessment is valid?",
                "description": "The dispute refers to section 140.",
            }
        ],
    )

    assert len(result) == 1
    assert result[0]["references"] == [
        {
            "legal_issue_id": 10,
            "provision_type": "section",
            "provision_number": "140",
            "subsection": None,
        }
    ]

from services.legal_research.legislation_references import (
    verify_legislation_document,
)


def test_verify_income_tax_ordinance_pdf_title():
    assert verify_legislation_document(
        "GOVERNMENT OF PAKISTAN\nINCOME TAX ORDINANCE, 2001\n"
        "Amended up to 30 June 2026",
        "Income Tax Ordinance, 2001",
    ) is True


def test_verify_constitution_pdf_title():
    assert verify_legislation_document(
        "THE CONSTITUTION OF THE ISLAMIC REPUBLIC OF PAKISTAN",
        "Constitution of Pakistan",
    ) is True


def test_reject_unrelated_pdf_title():
    assert verify_legislation_document(
        "THE COMPANIES ACT, 2017",
        "Income Tax Ordinance, 2001",
    ) is False


def test_reject_empty_pdf_title():
    assert verify_legislation_document(
        "",
        "Constitution of Pakistan",
    ) is False
