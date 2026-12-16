import pytest

from services.legal_research import provision_extractor
from services.legal_research.provision_extractor import (
    extract_article_from_pdf,
    ProvisionExtractionError,
)


def fake_pages(monkeypatch, pages):
    monkeypatch.setattr(
        provision_extractor,
        "extract_pdf_pages",
        lambda pdf_content: pages,
    )


def test_extract_article_9(monkeypatch):
    fake_pages(monkeypatch, [
        {
            "page_number": 1,
            "text": (
                "9. Security of person.__ "
                "No person shall be deprived of life or liberty "
                "save in accordance with law.\n"
                "10. Safeguards as to arrest and detention.__ "
                "No person who is arrested shall be detained."
            ),
        }
    ])

    result = extract_article_from_pdf(b"fake", "9")

    assert result["article_number"] == "9"
    assert "No person shall be deprived of life or liberty" in result["provision_text"]
    assert result["start_page"] == 1
    assert result["end_page"] == 1


def test_extract_article_10a(monkeypatch):
    fake_pages(monkeypatch, [
        {
            "page_number": 1,
            "text": (
                "10A. Right to fair trial.__ "
                "For the determination of his civil rights and obligations "
                "a person shall be entitled to a fair trial and due process.\n"
                "11. Slavery, forced labour, etc., prohibited.__ "
                "Slavery is non-existent and forbidden."
            ),
        }
    ])

    result = extract_article_from_pdf(b"fake", "10A")

    assert result["article_number"] == "10A"
    assert "fair trial and due process" in result["provision_text"]


def test_extract_article_8_across_pages(monkeypatch):
    fake_pages(monkeypatch, [
        {
            "page_number": 1,
            "text": (
                "8. Laws inconsistent with or in derogation of "
                "Fundamental Rights to be void.__ "
                "(1) Any law inconsistent with rights shall be void."
            ),
        },
        {
            "page_number": 2,
            "text": (
                "(2) The State shall not make any law which takes away "
                "or abridges the rights.\n"
                "9. Security of person.__ "
                "No person shall be deprived of life or liberty."
            ),
        },
    ])

    result = extract_article_from_pdf(b"fake", "8")

    assert "(1) Any law inconsistent" in result["provision_text"]
    assert "(2) The State shall not make any law" in result["provision_text"]
    assert result["start_page"] == 1
    assert result["end_page"] == 2


def test_missing_article_raises_error(monkeypatch):
    fake_pages(monkeypatch, [
        {
            "page_number": 1,
            "text": (
                "9. Security of person.__ "
                "No person shall be deprived of life or liberty."
            ),
        }
    ])

    with pytest.raises(ProvisionExtractionError):
        extract_article_from_pdf(b"fake", "99")


def test_invalid_article_number_raises_error(monkeypatch):
    with pytest.raises(ProvisionExtractionError):
        extract_article_from_pdf(b"fake", "Article 9")

def test_clean_extracted_provision_removes_amendment_footnotes():
    from services.legal_research.provision_extractor import clean_extracted_provision

    text = (
        "Article text remains.\n"
        "1Subs. by the Constitution Amendment Act, 2010.\n"
        "2Subs. by another Act.\n"
        "Clause (5) remains."
    )

    result = clean_extracted_provision(text)

    assert "Subs." not in result
    assert "Article text remains." in result
    assert "Clause (5) remains." in result


def test_clean_extracted_provision_removes_matching_pdf_wrapper():
    from services.legal_research.provision_extractor import clean_extracted_provision

    text = "1[10A. Right to fair trial. __A person shall receive due process.]"

    result = clean_extracted_provision(text)

    assert result.startswith("10A.")
    assert result.endswith("due process.")
    assert not result.endswith("]")


def test_clean_extracted_provision_preserves_inline_constitutional_brackets():
    from services.legal_research.provision_extractor import clean_extracted_provision

    text = "2[Majlis-e-Shoora (Parliament)] is the appropriate Legislature."

    result = clean_extracted_provision(text)

    assert result == text



def test_extract_section_111(monkeypatch):
    fake_pages(monkeypatch, [
        {
            "page_number": 1,
            "text": (
                "111. Unexplained income or assets.__ "
                "Where a person has unexplained income or assets, "
                "the provisions of this section shall apply.\n"
                "112. Tax on income.__ "
                "The tax shall be calculated according to law."
            ),
        }
    ])

    result = provision_extractor.extract_provision_from_pdf(
        b"fake", "section", "111"
    )

    assert result["provision_type"] == "section"
    assert result["provision_number"] == "111"
    assert "unexplained income or assets" in result["provision_text"]
    assert "112. Tax on income" not in result["provision_text"]


def test_extract_section_122(monkeypatch):
    fake_pages(monkeypatch, [
        {
            "page_number": 1,
            "text": (
                "122. Amendment of assessments.__ "
                "The Commissioner may amend an assessment "
                "in accordance with this section.\n"
                "123. Best judgment assessment.__ "
                "The Commissioner may make an assessment."
            ),
        }
    ])

    result = provision_extractor.extract_provision_from_pdf(
        b"fake", "section", "122"
    )

    assert result["provision_type"] == "section"
    assert result["provision_number"] == "122"
    assert "Commissioner may amend an assessment" in result["provision_text"]


def test_extract_section_140_subsection_on_next_line(monkeypatch):
    fake_pages(monkeypatch, [
        {
            "page_number": 1,
            "text": (
                "140. Recovery of tax from persons holding money "
                "on behalf of a taxpayer.\u2014\n"
                "(1) For the purpose of recovering any tax due by a "
                "taxpayer, the Commissioner may issue a notice.\n"
                "141. Tax clearance certificate.__ "
                "The Commissioner may issue a certificate."
            ),
        }
    ])

    result = provision_extractor.extract_provision_from_pdf(
        b"fake", "section", "140"
    )

    assert result["provision_number"] == "140"
    assert "For the purpose of recovering any tax due" in result["provision_text"]
    assert "141. Tax clearance certificate" not in result["provision_text"]

def test_extract_section_122_skips_table_of_contents(monkeypatch):
    fake_pages(monkeypatch, [
        {
            "page_number": 1,
            "text": (
                "CONTENTS\n"
                "122. Amendment of assessments ........ 250\n"
                "123. Best judgment assessment ........ 260\n"
            ),
        },
        {
            "page_number": 2,
            "text": (
                "122. Amendment of assessments.__ "
                "The Commissioner may amend an assessment "
                "in accordance with this section.\n"
                "123. Best judgment assessment.__ "
                "The Commissioner may make an assessment."
            ),
        },
    ])

    result = provision_extractor.extract_provision_from_pdf(
        b"fake", "section", "122"
    )

    assert result["provision_number"] == "122"
    assert result["start_page"] == 2
    assert "Commissioner may amend an assessment" in result["provision_text"]


def test_next_section_boundary_when_body_marker_is_on_next_line(monkeypatch):
    fake_pages(monkeypatch, [
        {
            "page_number": 1,
            "text": (
                "122. Amendment of assessments.__ "
                "The Commissioner may amend an assessment.\n"
                "123. Best judgment assessment.\n"
                "__The Commissioner may make an assessment."
            ),
        }
    ])

    result = provision_extractor.extract_provision_from_pdf(
        b"fake", "section", "122"
    )

    assert "The Commissioner may amend an assessment" in result["provision_text"]
    assert "Best judgment assessment" not in result["provision_text"]
    assert "The Commissioner may make an assessment" not in result["provision_text"]

def test_extract_specific_section_subsection(monkeypatch):
    fake_pages(monkeypatch, [
        {
            "page_number": 1,
            "text": (
                "122. Amendment of assessments.__ "
                "(1) The Commissioner may amend an assessment.\n"
                "(9) No amendment shall be made unless the taxpayer "
                "has been given an opportunity of being heard.\n"
                "(10) The Commissioner shall communicate the order."
            ),
        }
    ])

    result = provision_extractor.extract_provision_from_pdf(
        b"fake", "section", "122", subsection="9"
    )

    assert "opportunity of being heard" in result["provision_text"]
    assert "(1) The Commissioner" not in result["provision_text"]
    assert "(10) The Commissioner" not in result["provision_text"]


def test_extract_subsection_across_pages(monkeypatch):
    fake_pages(monkeypatch, [
        {
            "page_number": 1,
            "text": (
                "122. Amendment of assessments.__ "
                "(8) Previous subsection text.\n"
                "(9) No amendment shall be made unless the taxpayer"
            ),
        },
        {
            "page_number": 2,
            "text": (
                "has been given an opportunity of being heard.\n"
                "(10) The Commissioner shall communicate the order."
            ),
        },
    ])

    result = provision_extractor.extract_provision_from_pdf(
        b"fake", "section", "122", subsection="9"
    )

    assert "opportunity of being heard" in result["provision_text"]
    assert result["start_page"] == 1
    assert result["end_page"] == 2
    assert "(8) Previous subsection" not in result["provision_text"]
    assert "(10) The Commissioner" not in result["provision_text"]

def test_subsection_excludes_footnotes_and_next_section(monkeypatch):
    fake_pages(monkeypatch, [
        {
            "page_number": 1,
            "text": (
                "122. Amendment of assessments.__\n"
                "5[(9) No assessment shall be amended unless "
                "the taxpayer has been heard] 6[:\n"
                "7[Provided that order shall be made within one year "
                "of issuance of show cause notice.\n"
                "1 Added by the Finance Act, 2010.\n"
                "7 Provisos substituted by the Finance Act, 2025.\n"
                "   Provided that the old period was one hundred "
                "and eighty days.\n"
            ),
        },
        {
            "page_number": 2,
            "text": (
                "reasons to be recorded in writing, and shall not "
                "exceed ninety days.\n"
                "Provided further that adjournments shall be excluded.] ]\n"
                "1[122A. Revision by the Commissioner.?(1) "
                "The Commissioner may call for the record."
            ),
        },
    ])

    result = provision_extractor.extract_provision_from_pdf(
        b"fake", "section", "122", subsection="9"
    )

    extracted = result["provision_text"]

    assert "No assessment shall be amended" in extracted
    assert "within one year" in extracted
    assert "reasons to be recorded in writing" in extracted
    assert "Provided further" in extracted
    assert "Provisos substituted by the Finance Act, 2025" not in extracted
    assert "old period was one hundred" not in extracted
    assert "122A." not in extracted

def test_clean_extracted_provision_removes_chapter_header_and_page_number():
    text = (
        "5[(9) No assessment shall be amended.\n"
        "Chapter X - Procedure________________\n"
        "251\n"
        "reasons to be recorded in writing.\n"
    )

    cleaned = provision_extractor.clean_extracted_provision(text)

    assert "Chapter X" not in cleaned
    assert "\n251\n" not in cleaned
    assert "No assessment shall be amended" in cleaned
    assert "reasons to be recorded in writing" in cleaned


def test_clean_extracted_provision_preserves_numbered_legal_clauses():
    text = (
        "(1) The Commissioner may amend an assessment.\n"
        "(2) The taxpayer shall be given an opportunity of hearing.\n"
        "1. This Act may be called the Income Tax Ordinance.\n"
    )

    cleaned = provision_extractor.clean_extracted_provision(text)

    assert "(1) The Commissioner may amend an assessment." in cleaned
    assert "(2) The taxpayer shall be given an opportunity of hearing." in cleaned
    assert "1. This Act may be called the Income Tax Ordinance." in cleaned

def test_extract_article_199_stops_before_article_200(monkeypatch):
    fake_pages(monkeypatch, [{
        "page_number": 1,
        "text": (
            "199. Jurisdiction of High Courts.__ "
            "Each High Court shall have power to make an order.\n"
            "200. Appointment of Acting Chief Justice.__ "
            "The President may appoint an Acting Chief Justice."
        ),
    }])

    result = provision_extractor.extract_provision_from_pdf(
        b"fake", "article", "199"
    )

    assert "Each High Court" in result["provision_text"]
    assert "200. Appointment" not in result["provision_text"]
    assert "Acting Chief Justice" not in result["provision_text"]


def test_extract_section_122_stops_before_122a(monkeypatch):
    fake_pages(monkeypatch, [{
        "page_number": 1,
        "text": (
            "122. Amendment of assessments.__ "
            "The Commissioner may amend an assessment.\n"
            "1[122A. Revision by the Commissioner.__ "
            "The Commissioner may call for the record."
        ),
    }])

    result = provision_extractor.extract_provision_from_pdf(
        b"fake", "section", "122"
    )

    assert "may amend an assessment" in result["provision_text"]
    assert "122A." not in result["provision_text"]
    assert "call for the record" not in result["provision_text"]


def test_clean_extracted_provision_removes_bracketed_historical_footnotes():
    text = (
        "Every person shall be treated in accordance with law.\n"
        '1[The words "old text" substituted by the Constitution Act.]\n'
        "2 Added by the Constitution (Amendment) Act.\n"
        "No person shall be deprived of liberty save in accordance with law."
    )

    cleaned = provision_extractor.clean_extracted_provision(text)

    assert "Every person shall be treated" in cleaned
    assert "No person shall be deprived" in cleaned
    assert "old text" not in cleaned
    assert "Added by the Constitution" not in cleaned
