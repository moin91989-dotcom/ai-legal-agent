from sqlalchemy.orm import Session

from models.case import Case
from models.case_fact import CaseFact
from models.case_claim import CaseClaim
from models.legal_issue import LegalIssue
from models.legal_authority import LegalAuthority


DRAFT_TYPES = {
    "constitutional_petition": "Constitutional Petition",
    "written_reply": "Written Reply",
    "legal_application": "Legal Application",
    "legal_notice": "Legal Notice",
}


def _clean(value):
    return str(value).strip() if value is not None else ""


def build_legal_draft(
    db: Session,
    case_id: int,
    analysis_run_id: int,
    draft_type: str,
) -> dict:
    """Build an editable, source-conscious legal draft without AI calls or DB writes."""

    if draft_type not in DRAFT_TYPES:
        raise ValueError(
            f"Unsupported draft_type. Choose one of: {', '.join(DRAFT_TYPES)}"
        )

    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise ValueError("Case not found")

    facts = (
        db.query(CaseFact)
        .filter(
            CaseFact.case_id == case_id,
            CaseFact.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(CaseFact.id.asc())
        .all()
    )

    claims = (
        db.query(CaseClaim)
        .filter(
            CaseClaim.case_id == case_id,
            CaseClaim.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(CaseClaim.id.asc())
        .all()
    )

    issues = (
        db.query(LegalIssue)
        .filter(
            LegalIssue.case_id == case_id,
            LegalIssue.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(LegalIssue.priority.asc(), LegalIssue.id.asc())
        .all()
    )

    authorities = (
        db.query(LegalAuthority)
        .filter(LegalAuthority.case_id == case_id)
        .order_by(LegalAuthority.id.asc())
        .all()
    )

    case_name = _clean(case.case_name) or "[CASE NAME]"
    case_number = _clean(case.case_number) or "[CASE NUMBER]"
    # Keep unique recorded statements; do not present apparent court outcomes
    # or proposed relief as established facts.
    outcome_phrases = (
        "was set aside",
        "were set aside",
        "was quashed",
        "were quashed",
        "was remanded",
        "were remanded",
        "was dismissed",
        "were dismissed",
        "was allowed",
        "were allowed",
        "shall not be enforced",
        "shall cease to",
        "the court held",
        "the court declared",
        "the petition was accepted",
    )

    draft_facts = []
    seen_fact_text = set()

    for item in facts:
        fact_text = _clean(item.fact_text)
        if not fact_text:
            continue

        normalized = " ".join(fact_text.lower().split()).strip(" .,:;")
        if not normalized or normalized in seen_fact_text:
            continue

        if any(phrase in normalized for phrase in outcome_phrases):
            continue

        seen_fact_text.add(normalized)
        draft_facts.append(item)

        if len(draft_facts) >= 50:
            break

    facts_text = "\\n".join(
        f"{i}. {_clean(item.fact_text)} "
        f"[Recorded assertion ? NOT an established fact; "
        f"source: {'traceable' if item.source_document_id and _clean(item.source_snippet) and item.page_number is not None else 'REQUIRES SOURCE REVIEW'}"
        f"{', page ' + str(item.page_number) if item.page_number is not None else ''}]"
        for i, item in enumerate(draft_facts, 1)
    ) or "[INSERT FACTS VERIFIED AGAINST THE ORIGINAL RECORD]"

    claims_text = "\n".join(
        f"{i}. {_clean(item.claim_text)} "
        f"[Position: {_clean(item.claim_type) or 'not classified'}; "
        f"source: {'traceable' if item.source_document_id and _clean(item.source_snippet) and item.page_number is not None else 'REQUIRES REVIEW'}]"
        for i, item in enumerate(claims, 1)
    ) or "[INSERT THE PARTIES' PLEADED CLAIMS AND DEFENCES]"

    issue_lines = []
    for item in issues:
        question = _clean(item.issue_question)
        title = _clean(item.title)
        wording = question or title
        if wording:
            issue_lines.append(f"{len(issue_lines) + 1}. {wording}")

    issues_text = "\\n".join(issue_lines) or "[IDENTIFY THE QUESTIONS REQUIRING DETERMINATION]"

    authorities_text = "\n".join(
        f"{i}. {_clean(item.law_name)} — {_clean(item.provision_type)} "
        f"{_clean(item.provision_number)}"
        f"{': ' + _clean(item.provision_title) if item.provision_title else ''} "
        f"[Verification: {_clean(item.verification_status) or 'unverified'}]"
        for i, item in enumerate(authorities, 1)
    ) or "[INSERT VERIFIED STATUTES AND AUTHORITIES]"

    common_warning = (
        "IMPORTANT: This is an editable working template, not a filed pleading "
        "or legal opinion. Verify every fact against the original record, "
        "check current law and court rules, and obtain approval from a qualified lawyer."
    )

    templates = {
        "constitutional_petition": [
            ("IN THE COMPETENT COURT", "IN THE [NAME OF COURT]"),
            ("CASE TITLE", f"{case_name}\nCase No.: {case_number}"),
            ("PARTIES", "[INSERT COMPLETE PETITIONER AND RESPONDENT DETAILS]"),
            ("CONSTITUTIONAL JURISDICTION", "[INSERT THE PRECISE CONSTITUTIONAL JURISDICTION AND MAINTAINABILITY GROUNDS AFTER LAWYER REVIEW]"),
            ("FACTS", facts_text),
            ("GROUNDS", "[SET OUT EACH LEGAL GROUND SEPARATELY, WITH VERIFIED PROVISIONS AND RECORD REFERENCES]"),
            ("QUESTIONS OF LAW", issues_text),
            ("LEGAL PROVISIONS AND AUTHORITIES", authorities_text),
            ("RELIEF SOUGHT", "[INSERT THE EXACT RELIEF REQUESTED AND ANY INTERIM RELIEF, AS APPROVED BY COUNSEL]"),
            ("DOCUMENTS", "[LIST ANNEXURES WITH THEIR TITLES, DATES AND PAGE REFERENCES]"),
            ("VERIFICATION", "[INSERT REQUIRED VERIFICATION, SIGNATURE AND DATE IN ACCORDANCE WITH APPLICABLE RULES]"),
        ],
        "written_reply": [
            ("IN THE COMPETENT COURT", "IN THE [NAME OF COURT]"),
            ("CASE TITLE", f"{case_name}\nCase No.: {case_number}"),
            ("RESPONDING PARTY", "[INSERT RESPONDENT / DEFENDANT DETAILS AND AUTHORITY TO FILE]"),
            ("PRELIMINARY OBJECTIONS", "[INSERT ONLY OBJECTIONS SUPPORTED BY THE RECORD AND APPLICABLE LAW]"),
            ("PARA-WISE REPLY", "[RESPOND TO EACH PARAGRAPH OF THE ORIGINAL PLEADING: ADMIT, DENY, OR STATE NO KNOWLEDGE WITH REASONS]"),
            ("RELEVANT FACTS", facts_text),
            ("CLAIMS AND DEFENCES ON RECORD", claims_text),
            ("LEGAL ISSUES", issues_text),
            ("LEGAL PROVISIONS AND AUTHORITIES", authorities_text),
            ("PRAYER", "[INSERT THE PRECISE RELIEF SOUGHT BY THE RESPONDING PARTY]"),
            ("VERIFICATION", "[INSERT REQUIRED VERIFICATION, SIGNATURE AND DATE]"),
        ],
        "legal_application": [
            ("IN THE COMPETENT COURT", "IN THE [NAME OF COURT]"),
            ("CASE TITLE", f"{case_name}\nCase No.: {case_number}"),
            ("APPLICATION", "[INSERT THE EXACT TYPE OF APPLICATION AND APPLICABLE PROCEDURAL PROVISION]"),
            ("APPLICANT", "[INSERT APPLICANT DETAILS]"),
            ("FACTS AND BACKGROUND", facts_text),
            ("GROUNDS", "[INSERT RECORD-SUPPORTED GROUNDS AND EXPLAIN THE PROCEDURAL BASIS]"),
            ("LEGAL ISSUES", issues_text),
            ("LEGAL PROVISIONS AND AUTHORITIES", authorities_text),
            ("PRAYER", "[INSERT THE SPECIFIC ORDER OR DIRECTIONS REQUESTED]"),
            ("SUPPORTING DOCUMENTS", "[LIST VERIFIED ANNEXURES AND PAGE REFERENCES]"),
            ("VERIFICATION", "[INSERT REQUIRED AFFIDAVIT / VERIFICATION AND SIGNATURE DETAILS]"),
        ],
        "legal_notice": [
            ("LEGAL NOTICE", "[INSERT DATE AND MODE OF SERVICE]"),
            ("FROM", "[INSERT SENDER NAME AND ADDRESS]"),
            ("TO", "[INSERT RECIPIENT NAME AND ADDRESS]"),
            ("SUBJECT", f"Notice concerning: {case_name}"),
            ("BACKGROUND", facts_text),
            ("ASSERTED POSITION", claims_text),
            ("LEGAL BASIS", authorities_text),
            ("DEMAND / REQUIRED ACTION", "[INSERT A CLEAR, LAWFUL AND COUNSEL-APPROVED DEMAND]"),
            ("RESPONSE PERIOD", "[INSERT A PERIOD ONLY AFTER VERIFYING THE APPLICABLE LAW OR CONTRACT]"),
            ("CONSEQUENCES", "[INSERT ONLY LEGALLY SUPPORTABLE CONSEQUENCES AFTER COUNSEL REVIEW]"),
            ("SENDER / COUNSEL", "[INSERT NAME, SIGNATURE AND CONTACT DETAILS]"),
        ],
    }

    sections = [
        {"heading": heading, "content": content}
        for heading, content in templates[draft_type]
    ]

    draft_text = "\n\n".join(
        f"{section['heading']}\n{section['content']}"
        for section in sections
    )

    return {
        "case_id": case_id,
        "analysis_run_id": analysis_run_id,
        "draft_type": draft_type,
        "draft_title": DRAFT_TYPES[draft_type],
        "case_name": case_name,
        "case_number": case_number,
        "sections": sections,
        "draft_text": draft_text,
        "counts": {
            "facts_used": len(draft_facts),
            "claims_used": len(claims),
            "legal_issues_used": len(issues),
            "case_wide_authorities_used": len(authorities),
            "unverified_authorities": sum(
                1 for item in authorities
                if (_clean(item.verification_status).lower() != "verified")
            ),
        },
        "editable": True,
        "persisted": False,
        "generation_method": "deterministic_template",
        "warnings": [
            "All generated text is an editable working draft, not a final pleading.",
            "Facts and claims are reproduced from saved records and are not independently established.",
            "Fact statements are deduplicated and limited to 50; apparent court-outcome statements are excluded pending verification.",
            "Authorities are case-wide records; unverified authorities must not be cited as verified law.",
            "Bracketed instructions require completion and lawyer review.",
            common_warning,
        ],
    }
