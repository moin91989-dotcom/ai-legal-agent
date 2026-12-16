from services.legal_research import provision_extractor as extractor


def run_with_pdf_text(monkeypatch, text, kind, number, subsection=None):
    monkeypatch.setattr(
        extractor,
        "extract_pdf_pages",
        lambda _content: [{"page_number": 1, "text": text}],
    )
    return extractor.extract_provision_from_pdf(
        b"fake-pdf",
        kind,
        number,
        subsection,
    )


def test_section_122_stops_before_122a(monkeypatch):
    text = (
        "122. Amendment of assessments.—(1) Current section 122 text.\n"
        "(2) More current section text.\n"
        "122A. Revision by the Commissioner.—(1) Section 122A text.\n"
        "(2) More 122A text.\n"
        "122B. Revision by Chief Commissioner.—(1) Section 122B text."
    )
    result = run_with_pdf_text(monkeypatch, text, "section", "122")
    assert "Current section 122 text" in result["raw_provision_text"]
    assert "Revision by the Commissioner" not in result["raw_provision_text"]
    assert "122B." not in result["raw_provision_text"]


def test_article_199_stops_before_article_200(monkeypatch):
    text = (
        "199. Jurisdiction of High Court.—(1) Article 199 text.\n"
        "(1A) Actual constitutional clause.\n"
        "(2) More Article 199 text.\n"
        "200. Transfer of High Court Judges.—(1) Article 200 text."
    )
    result = run_with_pdf_text(monkeypatch, text, "article", "199")
    assert "Article 199 text" in result["raw_provision_text"]
    assert "(1A) Actual constitutional clause" in result["raw_provision_text"]
    assert "Transfer of High Court Judges" not in result["raw_provision_text"]


def test_section_122_subsection_9_preserves_both_provisos(monkeypatch):
    text = (
        "122. Amendment of assessments.—(1) Earlier text.\n"
        "(9) No assessment shall be amended unless the taxpayer "
        "has been provided an opportunity of being heard.\n"
        "Provided that the order shall be made within one year.\n"
        "Provided further that specified adjournment periods "
        "shall be excluded.\n"
        "122A. Revision by the Commissioner.—(1) Next provision."
    )
    result = run_with_pdf_text(
        monkeypatch, text, "section", "122", subsection="9"
    )
    assert "No assessment shall be amended" in result["raw_provision_text"]
    assert "Provided that the order shall be made within one year" in result["raw_provision_text"]
    assert "Provided further that specified adjournment periods" in result["raw_provision_text"]
    assert "Revision by the Commissioner" not in result["raw_provision_text"]



def test_article_4_multiline_commencement_footnote_removed():
    text = (
        "4. Right of individuals to be dealt with in accordance with law.?"
        "(1) Every person has the right to protection of law.\n"
        "(2) In particular?\n"
        "(a) No action detrimental to life or liberty shall be taken.\n"
        "1The provisions of the Constitution except those of Articles 6, "
        "8 to 28, (both inclusive) shall come into force on the date "
        "specified by notification.\n"
        "S.R.O.  company notification published in the Gazette.\n"
        "Page 12 of 176\n"
        "(b) No person shall be prevented from doing that which is not "
        "prohibited by law.\n"
        "(c) No person shall be compelled to do that which the law "
        "does not require."
    )

    result = extractor.clean_extracted_provision(text)

    assert "Every person has the right" in result
    assert "(a) No action detrimental" in result
    assert "(b) No person shall be prevented" in result
    assert "(c) No person shall be compelled" in result
    assert "The provisions of the Constitution" not in result
    assert "S.R.O." not in result
    assert "Page 12 of 176" not in result


def test_article_199_footnote_removed_without_losing_real_clauses():
    text = (
        "(1A) Actual constitutional clause.\n"
        "(3A) Another actual constitutional clause.\n"
        "(3B) Another preserved clause.\n"
        "4Clause (4B) restored by the Constitution "
        "(Eighteenth Amendment) Act, 2010.\n"
        "(4B) Actual current constitutional clause."
    )

    result = extractor.clean_extracted_provision(text)

    assert "(1A) Actual constitutional clause" in result
    assert "(3A) Another actual constitutional clause" in result
    assert "(3B) Another preserved clause" in result
    assert "(4B) Actual current constitutional clause" in result
    assert "Clause (4B) restored" not in result


def test_section_122_footnotes_removed_but_current_provisos_preserved():
    text = (
        "(9) No assessment shall be amended unless the taxpayer "
        "has been provided an opportunity of being heard.\n"
        "Provided that the order shall be made within one year.\n"
        "1 Sub-section (9) substituted by the Finance Act, 2021.\n"
        "Provided further that specified adjournment periods "
        "shall be excluded."
    )

    result = extractor.clean_extracted_provision(text)

    assert "(9) No assessment shall be amended" in result
    assert "Provided that the order shall be made within one year" in result
    assert "Provided further that specified adjournment periods" in result
    assert "substituted by the Finance Act" not in result
