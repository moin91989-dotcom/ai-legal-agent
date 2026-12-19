from pathlib import Path
from fpdf import FPDF
from models.case import Case
from models.case_event import CaseEvent
from models.case_contradiction import CaseContradiction
from services.case_strength_assessment import build_case_strength_assessment
from services.lawyer_preparation import build_lawyer_preparation
from services.legal_drafting import build_legal_draft


def _plain(value):
    if value is None:
        return ""
    return str(value).replace("\r", " ").replace("\n", " ").strip()


def build_final_case_report(db, case_id: int, analysis_run_id: int) -> dict:
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise ValueError("Case not found")

    strength = build_case_strength_assessment(db, case_id, analysis_run_id)
    preparation = build_lawyer_preparation(db, case_id, analysis_run_id)
    draft = build_legal_draft(
        db, case_id, analysis_run_id, "constitutional_petition"
    )

    events = (
        db.query(CaseEvent)
        .filter(
            CaseEvent.case_id == case_id,
            CaseEvent.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(CaseEvent.id.asc())
        .all()
    )

    contradictions = (
        db.query(CaseContradiction)
        .filter(
            CaseContradiction.case_id == case_id,
            CaseContradiction.ai_analysis_run_id == analysis_run_id,
        )
        .order_by(CaseContradiction.id.asc())
        .all()
    )

    timeline = []
    for event in events:
        timeline.append({
            column.name: getattr(event, column.name, None)
            for column in CaseEvent.__table__.columns
            if column.name not in {"id", "case_id", "ai_analysis_run_id"}
        })

    discrepancies = []
    for item in contradictions:
        discrepancies.append({
            column.name: getattr(item, column.name, None)
            for column in CaseContradiction.__table__.columns
            if column.name not in {"id", "case_id", "ai_analysis_run_id"}
        })

    return {
        "case_id": case_id,
        "analysis_run_id": analysis_run_id,
        "case_name": _plain(case.case_name),
        "case_number": _plain(case.case_number),
        "generated_from_saved_records": True,
        "timeline": timeline,
        "possible_discrepancies": discrepancies,
        "strength_and_risk_assessment": strength,
        "lawyer_preparation": preparation,
        "working_draft": {
            "draft_type": draft["draft_type"],
            "draft_text": draft["draft_text"],
            "warnings": draft["warnings"],
        },
        "important_notice": (
            "This is an AI-assisted working report, not a legal opinion. "
            "Facts, claims, contradictions, authorities and draft pleadings "
            "require verification by qualified counsel against original records."
        ),
    }


def render_final_report_pdf(report: dict) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    regular_font = Path(r"C:\Windows\Fonts\arial.ttf")
    bold_font = Path(r"C:\Windows\Fonts\arialbd.ttf")
    unicode_font = regular_font.exists() and bold_font.exists()

    if unicode_font:
        pdf.add_font("ReportArial", "", str(regular_font))
        pdf.add_font("ReportArial", "B", str(bold_font))
        font_name = "ReportArial"
    else:
        font_name = "Arial"

    def clean(value):
        text = str(value or "")
        text = text.replace("\\r", " ").replace("\\n", "\n")
        text = text.replace("\\\\n", "\n")
        return text.strip()

    def write(text, bold=False, size=9, height=5):
        text = clean(text)
        if not text:
            return
        if not unicode_font:
            replacements = {
                "?": "'", "?": "'", "?": '"', "?": '"',
                "?": "-", "?": "-", "?": "-", "?": "Section ",
                "?": "...", "\u00a0": " ",
            }
            for old, new in replacements.items():
                text = text.replace(old, new)
            text = text.encode("latin-1", "replace").decode("latin-1")

        pdf.set_font(font_name, "B" if bold else "", size)
        for paragraph in text.split("\n"):
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(0, height, paragraph if paragraph else " ")

    def heading(text):
        write(text, bold=True, size=13, height=8)

    def get_list(obj, *keys):
        if not isinstance(obj, dict):
            return []
        for key in keys:
            value = obj.get(key)
            if isinstance(value, list):
                return value
        return []

    def get_text(record, *keys):
        if not isinstance(record, dict):
            return clean(record)
        for key in keys:
            value = record.get(key)
            if value not in (None, ""):
                return clean(value)
        return ""

    def unique_records(records, key_fields):
        seen = set()
        result = []
        for item in records:
            if not isinstance(item, dict):
                continue
            values = tuple(
                clean(item.get(key)).casefold()
                for key in key_fields
            )
            if values in seen:
                continue
            seen.add(values)
            result.append(item)
        return result

    def outcome_text(record):
        text = " ".join(
            clean(record.get(key))
            for key in ("event_description", "description", "source_snippet", "event_type")
        ).casefold()
        phrases = (
            "set aside", "set-aside", "remanded", "remand",
            "quashed", "dismissed", "petition allowed",
            "shall not be enforced", "restriction shall cease",
            "recovery shall cease",
        )
        return any(phrase in text for phrase in phrases)

    write("FINAL CASE PREPARATION REPORT", bold=True, size=16, height=10)
    write(f"Case: {report.get('case_name', '')}", bold=True, size=11)
    write(f"Case Number: {report.get('case_number', '')}")
    write(f"Analysis Run: {report.get('analysis_run_id', '')}")
    write("Prepared from saved case records. This report does not independently verify those records.")
    write("")

    strength = report.get("strength_and_risk_assessment", {})
    prep = report.get("lawyer_preparation", {})

    heading("EXECUTIVE REVIEW")
    if isinstance(strength, dict):
        for key in ("overall_assessment", "assessment", "summary", "overall_rating"):
            if strength.get(key):
                write(f"{key.replace('_', ' ').title()}: {strength[key]}")
    for key in ("summary", "counts"):
        value = prep.get(key) if isinstance(prep, dict) else None
        if isinstance(value, dict):
            write(key.replace("_", " ").title(), bold=True)
            for name, number in value.items():
                if not isinstance(number, (dict, list)):
                    write(f"- {name.replace('_', ' ').title()}: {number}")

    if isinstance(strength, dict):
        for key, label in (
            ("strengths", "Recorded Strength Indicators"),
            ("weaknesses", "Weaknesses Requiring Review"),
            ("evidence_gaps", "Evidence Gaps"),
            ("risks", "Risks Requiring Review"),
        ):
            items = strength.get(key, [])
            if isinstance(items, list) and items:
                write(label, bold=True, size=10)
                for item in items[:12]:
                    if isinstance(item, dict):
                        desc = get_text(item, "description", "reason", "title", "name", "detail")
                        write(f"- {desc or str(item)}")
                    else:
                        write(f"- {item}")

    heading("LEGAL ISSUES")
    issues = get_list(prep, "legal_issues")
    if issues:
        seen_questions = set()
        for item in issues:
            question = get_text(item, "issue_question", "question", "title", "description")
            if not question:
                continue
            normalized = question.casefold().strip(" ?. ")
            if normalized in seen_questions:
                continue
            seen_questions.add(normalized)
            write(f"- {question}")
    else:
        write("No separately serialized legal issues were available in the saved preparation records.")

    heading("CHRONOLOGY")
    timeline = report.get("timeline", [])
    if not isinstance(timeline, list):
        timeline = []

    normal_events = []
    outcome_events = []
    seen_events = set()

    for event in timeline:
        if not isinstance(event, dict):
            continue
        description = get_text(event, "event_description", "description", "title")
        date = get_text(event, "event_date", "date")
        snippet = get_text(event, "source_snippet")
        if outcome_text(event):
            outcome_events.append(event)
            continue
        key = (date.casefold(), description.casefold())
        if not description or key in seen_events:
            continue
        seen_events.add(key)
        normal_events.append(event)

    normal_events.sort(
        key=lambda event: (
            get_text(event, "event_date", "date") or "9999-99-99",
            get_text(event, "event_description", "description", "title").casefold(),
        )
    )

    write(f"Saved timeline records: {len(timeline)}")
    write(f"Unique chronology entries shown: {len(normal_events)}")
    write("Repeated entries with the same date and description are consolidated.")
    for event in normal_events:
        date = get_text(event, "event_date", "date") or "Date not recorded"
        desc = get_text(event, "event_description", "description", "title")
        status = get_text(event, "source_status", "verification_status")
        snippet = get_text(event, "source_snippet")
        write(f"{date} - {desc}")
        if status:
            write(f"  Source status: {status}")
        if snippet:
            write(f"  Source extract: {snippet[:350]}")

    if outcome_events:
        heading("UNVERIFIED COURT-OUTCOME / PROPOSED-RELIEF TEXT")
        write(
            f"{len(outcome_events)} timeline record(s) contain outcome-like wording. "
            "They are excluded from the factual chronology because the saved text may "
            "describe proposed relief or fictional scenario wording. Do not treat them "
            "as an actual judicial decision without the original signed court order."
        )
        for event in outcome_events:
            write(
                f"Record: {get_text(event, 'event_description', 'description')} "
                f"| Date: {get_text(event, 'event_date', 'date') or 'not recorded'}"
            )
            snippet = get_text(event, "source_snippet")
            if snippet:
                write(f"  Source extract: {snippet[:350]}")

    heading("POSSIBLE DISCREPANCIES")
    discrepancies = report.get("possible_discrepancies", [])
    write(f"Saved discrepancy records: {len(discrepancies) if isinstance(discrepancies, list) else 0}")
    if isinstance(discrepancies, list):
        for item in discrepancies[:20]:
            write(f"- {item}")

    heading("FACTS FOR HEARING - SELECTED RECORDS")
    facts = get_list(prep, "facts_for_hearing")
    write(f"Saved fact records: {len(facts)}")
    fact_seen = set()
    shown_facts = 0
    for item in facts:
        value = get_text(item, "fact", "fact_text", "description", "text", "statement", "content")
        if not value:
            continue
        key = value.casefold()
        if key in fact_seen:
            continue
        fact_seen.add(key)
        shown_facts += 1
        write(f"{shown_facts}. {value[:500]}")
        if shown_facts >= 25:
            break
    if len(facts) > shown_facts:
        write(f"{len(facts) - shown_facts} additional fact record(s) omitted from this concise PDF view; consult the case record.")

    heading("CLAIMS AND ORAL SUBMISSION PREPARATION")
    claims = get_list(prep, "oral_submission_preparation", "claims_and_defences")
    write(f"Saved claim / preparation records: {len(claims)}")
    claim_seen = set()
    shown_claims = 0
    for item in claims:
        position = get_text(item, "position", "claim_text", "description", "text", "title")
        if not position:
            continue
        # Legal questions are already listed in the Legal Issues section.
        if position.casefold().startswith("whether "):
            continue
        key = position.casefold()
        if key in claim_seen:
            continue
        claim_seen.add(key)
        shown_claims += 1
        write(f"{shown_claims}. {position[:450]}")
        if shown_claims >= 25:
            break
    if len(claims) > shown_claims:
        write("Repeated legal questions and further raw claim records are not repeated in this concise section; review the complete case record.")

    heading("QUESTIONS FOR COUNSEL")
    questions = get_list(prep, "questions_for_counsel")
    for item in questions[:15]:
        question = get_text(item, "question", "title", "description")
        if question:
            write(f"- {question}")

    heading("EVIDENCE AND VERIFICATION CHECKLIST")
    checklist = get_list(prep, "evidence_and_verification_checklist")
    for item in checklist:
        task = get_text(item, "task", "description", "title")
        if task:
            priority = get_text(item, "priority")
            write(f"- [{priority or 'review'}] {task}")

    heading("PRECEDENT REVIEW")
    precedent_data = prep.get("precedent_review", {}) if isinstance(prep, dict) else {}
    if isinstance(precedent_data, dict):
        for category in ("supporting", "adverse", "distinguishable", "pending_lawyer_review"):
            records = precedent_data.get(category, [])
            if not isinstance(records, list):
                continue
            write(f"{category.replace('_', ' ').title()}: {len(records)} record(s)", bold=True)
            for item in records[:10]:
                title = get_text(item, "title", "case_name")
                citation = get_text(item, "citation")
                status = get_text(item, "lawyer_review_status", "review_status")
                write(f"- {title} | {citation} | Review: {status or 'not specified'}")
                reasoning = get_text(item, "reasoning")
                if reasoning:
                    write(f"  Reasoning (unverified): {reasoning[:500]}")
    write("A pending precedent is not an approved or verified authority.")

    heading("LEGAL AUTHORITIES")
    draft_data = report.get("working_draft", {})
    draft_text_for_authorities = (
        clean(draft_data.get("draft_text", ""))
        if isinstance(draft_data, dict)
        else ""
    )

    section_start = draft_text_for_authorities.find(
        "LEGAL PROVISIONS AND AUTHORITIES"
    )
    section_end = draft_text_for_authorities.find(
        "RELIEF SOUGHT", section_start + 1
    ) if section_start >= 0 else -1

    authority_lines = []
    if section_start >= 0:
        authority_section = draft_text_for_authorities[
            section_start + len("LEGAL PROVISIONS AND AUTHORITIES"):
            section_end if section_end > section_start else None
        ]
        for line in authority_section.splitlines():
            line = line.strip()
            number = line.partition(".")[0]
            if number.isdigit() and line[len(number):].startswith("."):
                authority_lines.append(line)

    if authority_lines:
        for line in authority_lines[:20]:
            write(line)
    else:
        write(
            "The saved assessment reports that legal authorities require "
            "verification against authoritative sources."
        )

    heading("WORKING LEGAL DRAFT")
    draft = report.get("working_draft", {})
    if isinstance(draft, dict):
        write(f"Draft type: {draft.get('draft_type', 'not specified')}")
        draft_text = clean(draft.get("draft_text", ""))
        if draft_text:
            max_chars = 12000
            write(draft_text[:max_chars])
            if len(draft_text) > max_chars:
                write(
                    f"[PDF view shortened: {len(draft_text) - max_chars} further characters omitted. "
                    "The editable draft remains available in the application.]",
                    bold=True
                )
        warnings = draft.get("warnings", [])
        if isinstance(warnings, list):
            heading("DRAFT WARNINGS")
            for warning in warnings:
                write(f"- {warning}")

    heading("HEARING CHECKLIST")
    hearing = get_list(prep, "hearing_checklist")
    for item in hearing:
        if isinstance(item, dict):
            text = get_text(item, "task", "description", "title")
        else:
            text = clean(item)
        if text:
            write(f"- {text}")

    heading("IMPORTANT NOTICE")
    write(report.get("important_notice", "AI-assisted working report; lawyer verification is required."), bold=True)
    write(
        "All facts and claims are recorded assertions unless independently established. "
        "Extraction confidence is not proof of truth. Verify original documents, page references, "
        "current law, court orders and procedural requirements before relying on this report."
    )

    return bytes(pdf.output())



