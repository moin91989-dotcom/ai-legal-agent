import json
import math

from services.case_analysis import CaseAnalysisError, _call_groq, _extract_json


ALLOWED_CLASSIFICATIONS = {
    "supporting",
    "adverse",
    "distinguishable",
}


def _validate_precedent_classification(data):
    if not isinstance(data, dict):
        raise CaseAnalysisError("Precedent classification must be a JSON object.")

    classification = data.get("classification")
    if not isinstance(classification, str):
        raise CaseAnalysisError("Invalid precedent classification.")

    classification = classification.strip().lower()
    if classification not in ALLOWED_CLASSIFICATIONS:
        raise CaseAnalysisError("Unsupported precedent classification.")

    reasoning = data.get("reasoning")
    if not isinstance(reasoning, str) or len(reasoning.strip()) < 30:
        raise CaseAnalysisError("Precedent reasoning is missing or too short.")

    validated = {
        "classification": classification,
        "reasoning": reasoning.strip()[:5000],
    }

    for field in ("fact_similarity", "issue_similarity"):
        value = data.get(field)
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or not 0 <= value <= 100
        ):
            raise CaseAnalysisError(f"Invalid {field} score.")
        validated[field] = float(value)

    confidence = data.get("confidence")
    if (
        isinstance(confidence, bool)
        or not isinstance(confidence, (int, float))
        or not math.isfinite(confidence)
        or not 0 <= confidence <= 1
    ):
        raise CaseAnalysisError("Invalid precedent confidence.")

    validated["confidence"] = float(confidence)
    return validated


def classify_precedent(
    case_context,
    issue_context,
    judgment_metadata,
    judgment_analysis,
):
    if not all(
        isinstance(value, dict)
        for value in (
            case_context,
            issue_context,
            judgment_metadata,
            judgment_analysis,
        )
    ):
        raise CaseAnalysisError("Precedent classification context must use objects.")

    summary = judgment_analysis.get("summary")
    holding = judgment_analysis.get("holding")

    if not isinstance(summary, str) or len(summary.strip()) < 20:
        raise CaseAnalysisError("Judgment analysis summary is insufficient.")

    if not isinstance(holding, str) or not holding.strip():
        raise CaseAnalysisError("Judgment holding is insufficient.")

    def bounded_text(value, limit):
        if not isinstance(value, str):
            return ""
        return value[:limit]

    bounded_case = {
        "case_name": bounded_text(case_context.get("case_name"), 300),
        "case_number": bounded_text(case_context.get("case_number"), 200),
        "case_type": bounded_text(case_context.get("case_type"), 200),
        "description": bounded_text(case_context.get("description"), 2000),
        "claims": [
            {
                "claim_type": bounded_text(claim.get("claim_type"), 100),
                "claim_text": bounded_text(claim.get("claim_text"), 600),
                "raised_by_party_id": claim.get("raised_by_party_id"),
                "source_snippet": bounded_text(claim.get("source_snippet"), 300),
                "extraction_confidence": claim.get("extraction_confidence"),
            }
            for claim in (
                case_context.get("claims", [])[:10]
                if isinstance(case_context.get("claims", []), list)
                else []
            )
            if isinstance(claim, dict)
        ],
    }

    bounded_issue = {
        key: bounded_text(issue_context.get(key), limit)
        for key, limit in {
            "title": 500,
            "issue_question": 1500,
            "description": 1500,
            "category": 200,
            "priority": 100,
        }.items()
    }
    bounded_issue["confidence"] = issue_context.get("confidence")

    bounded_metadata = {
        key: bounded_text(judgment_metadata.get(key), 500)
        for key in (
            "title", "citation", "court", "case_number",
            "bench", "judges", "source_url", "source_name",
            "verification_status",
        )
    }
    bounded_metadata["decision_date"] = bounded_text(
        judgment_metadata.get("decision_date"), 100
    )

    context = {
        "current_case": bounded_case,
        "current_legal_issue": bounded_issue,
        "prior_judgment": bounded_metadata,
        "prior_judgment_analysis": {
            "summary": (judgment_analysis.get("summary") or "")[:6000],
            "legal_issues": (judgment_analysis.get("legal_issues") or "")[:3000],
            "parties_arguments": (judgment_analysis.get("parties_arguments") or "")[:5000],
            "court_reasoning": (judgment_analysis.get("court_reasoning") or "")[:7000],
            "holding": (judgment_analysis.get("holding") or "")[:3000],
            "legal_principles": (judgment_analysis.get("legal_principles") or "")[:5000],
            "relevant_paragraphs": (judgment_analysis.get("relevant_paragraphs") or "")[:3000],
        },
    }

    serialized_context = json.dumps(
        context,
        ensure_ascii=False,
        default=str,
    )

    if len(serialized_context) > 60000:
        raise CaseAnalysisError("Precedent classification context is too large.")

    prompt = f"""
You are assisting a Pakistani lawyer with preliminary precedent research.

Compare the current case and its legal issue with the supplied prior judgment
and its existing analysis. Use only the supplied information.

Return exactly one JSON object with these fields:
- classification: supporting, adverse, or distinguishable
- reasoning: concise but substantive explanation grounded in the supplied evidence
- fact_similarity: estimated score from 0 to 100
- issue_similarity: estimated score from 0 to 100
- confidence: estimated confidence from 0 to 1

Classification guidance:
- supporting: the prior judgment's holding or legal principle appears to support
  the current legal position on the supplied issue.
- adverse: the prior judgment's holding or legal principle appears to undermine
  the current legal position on the supplied issue.
- distinguishable: material factual or legal differences limit the judgment's
  relevance to the current issue.

Important safeguards:
- A party's allegation, claim, submission, or defence is not an established fact
  unless the supplied judgment analysis expressly identifies it as a court finding.
- Do not treat similarity scores as objective or verified measurements.
- Do not invent facts, holdings, legal provisions, citations, or court findings.
- Do not infer that a judgment is binding or persuasive from the model's own
  assumptions about court hierarchy.
- If the supplied evidence does not justify a reliable comparison, do not guess.
  Return low confidence and explain the missing evidence.
- Distinguish the court's actual holding from incidental observations.
- Do not provide a final legal opinion.

SUPPLIED CONTEXT:
{serialized_context}
"""

    response = _call_groq(prompt)
    parsed = _extract_json(response)
    return _validate_precedent_classification(parsed)
