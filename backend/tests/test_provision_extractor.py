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
