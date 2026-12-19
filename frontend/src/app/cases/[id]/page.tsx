
"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { apiFetch } from "@/lib/api";

type Case = {
  case_id: number;
  case_name: string;
  case_number: string | null;
  case_type: string | null;
  description: string | null;
  status: string;
  created_at: string | null;
  updated_at: string | null;
};

type DocumentItem = {
  id: number;
  case_id: number;
  filename: string;
  file_type: string;
  processing_status: string;
  page_count: number | null;
  uploaded_at: string | null;
  processing_job_id: number | null;
  processing_job_status: string | null;
};

type AnalysisParty = {
  name: string;
  role: string | null;
  source_document: string | null;
  source_snippet: string | null;
  page_number: number | null;
  confidence: number | null;
};

type AnalysisFact = {
  fact_text: string;
  fact_type: string | null;
  source_document: string | null;
  source_snippet: string | null;
  page_number: number | null;
  confidence: number | null;
};

type AnalysisEvent = {
  event_date: string | null;
  event_description: string;
  source_document: string | null;
  source_snippet: string | null;
  page_number: number | null;
  confidence: number | null;
};

type AnalysisClaim = {
  claim_text: string;
  claim_type: string | null;
  source_document: string | null;
  source_snippet: string | null;
  page_number: number | null;
  confidence: number | null;
};

type AnalysisResult = {
  summary: string;
  parties: AnalysisParty[];
  facts: AnalysisFact[];
  events: AnalysisEvent[];
  claims: AnalysisClaim[];
};

type TimelineEvent = AnalysisEvent & {
  id: number;
  event_order: number | null;
};

type TimelineResponse = {
  case_id: number;
  analysis_run_id: number;
  total_events: number;
  dated_events: TimelineEvent[];
  undated_events: TimelineEvent[];
};

type ContradictionSource = {
  type: string;
  record_id: number;
  text: string;
  document_id: number | null;
  document_name: string | null;
  page_number: number | null;
  snippet: string | null;
};

type CaseContradiction = {
  id: number;
  case_id: number;
  analysis_run_id: number;
  conflict_type: string;
  source_a: ContradictionSource;
  source_b: ContradictionSource;
  explanation: string;
  confidence: number | null;
  severity: string;
  review_status: string;
  review_note: string | null;
  reviewed_at: string | null;
  created_at: string | null;
};

type ContradictionsResponse = {
  case_id: number;
  analysis_run_id: number;
  total_contradictions: number;
  newly_detected?: number;
  contradictions: CaseContradiction[];
};

type ResearchRun = {
  id: number;
  case_id: number;
  status: string;
  progress: number;
  current_stage: string | null;
  error_message: string | null;
  research_config?: Record<string, unknown> | null;
};

type LegalIssue = {
  id: number;
  title: string;
  issue_question: string | null;
  description: string | null;
  category: string | null;
  priority: string | null;
  confidence: number | null;
  status: string | null;
};

type LegalAuthority = {
  id: number;
  law_name: string;
  provision_type: string | null;
  provision_number: string | null;
  provision_title: string | null;
  provision_text: string | null;
  jurisdiction: string | null;
  source_url: string | null;
  verification_status: string | null;
};

type ResearchSource = {
  id: number;
  source_name: string;
  source_type: string;
  source_url: string;
  verification_status: string;
  verification_notes: string | null;
};

type JudgmentItem = {
  id: number;
  title: string | null;
  citation: string | null;
  case_number: string | null;
  court: string | null;
  bench: string | null;
  judges: string[] | null;
  decision_date: string | null;
  source_url: string | null;
  source_name: string | null;
  verification_status: string | null;
  retrieval_status: string | null;
};

type PrecedentItem = {
  id: number;
  legal_issue_id: number | null;
  judgment_id: number;
  classification: "supporting" | "adverse" | "distinguishable";
  reasoning: string | null;
  fact_similarity: number | null;
  issue_similarity: number | null;
  authority_level: string | null;
  confidence: number | null;
  lawyer_review_status: "pending" | "approved" | "rejected" | "corrected";
  lawyer_notes: string | null;
};

type ResearchReport = {
  research_run: ResearchRun;
  legal_issues: LegalIssue[];
  legal_authorities: LegalAuthority[];
  judgments: JudgmentItem[];
  judgment_analyses: Record<string, unknown>[];
  precedents: PrecedentItem[];
  research_sources: ResearchSource[];
  research_queries: Record<string, unknown>[];
  generated_at: string;
};
type AssessmentItem = {
  type: string;
  count?: number;
  detail: string;
};

type AssessmentPrecedent = {
  precedent_id: number;
  judgment_id: number;
  judgment_title: string | null;
  citation: string | null;
  court: string | null;
  classification: string;
  review_status: string;
  reasoning: string | null;
  confidence: number | null;
  fact_similarity: number | null;
  issue_similarity: number | null;
};

type AssessmentLegalIssue = {
  id: number;
  title: string;
  question: string | null;
  priority: string | null;
  status: string | null;
};

type AssessmentDiscrepancy = {
  id: number;
  conflict_type: string;
  severity: string;
  explanation: string;
  review_status: string;
};

type LawyerPreparation = {
  case_id: number;
  analysis_run_id: number;
  summary: Record<string, unknown>;
  counts: Record<string, number>;
  legal_issues: unknown[];
  facts_for_hearing: unknown[];
  claims_and_defences: unknown[];
  chronology: unknown[];
  questions_for_counsel: unknown[];
  oral_submission_preparation: unknown[];
  precedent_review: Record<string, unknown>;
  evidence_and_verification_checklist: unknown[];
  possible_discrepancies: unknown[];
  hearing_checklist: unknown[];
  scope_notes: unknown[];
};
type CaseStrengthAssessment = {
  case_id: number;
  analysis_run_id: number;
  assessment_type: string;
  overall_rating: string;
  overall_reason: string;
  counts: {
    facts: number;
    traceable_facts: number;
    facts_needing_source_review: number;
    claims_and_defences: number;
    events: number;
    legal_issues: number;
    case_wide_authorities: number;
    verified_authorities: number;
    authorities_needing_verification: number;
    reviewed_precedents: number;
    supporting_precedents: number;
    adverse_precedents: number;
    distinguishable_precedents: number;
    pending_precedents: number;
    rejected_precedents_excluded: number;
    possible_discrepancies_needing_review: number;
  };
  strengths: AssessmentItem[];
  weaknesses: AssessmentItem[];
  evidence_gaps: AssessmentItem[];
  risks: AssessmentItem[];
  legal_issues: AssessmentLegalIssue[];
  precedent_review: {
    supporting: AssessmentPrecedent[];
    adverse: AssessmentPrecedent[];
    distinguishable: AssessmentPrecedent[];
    pending: AssessmentPrecedent[];
    rejected_excluded: AssessmentPrecedent[];
  };
  contradiction_review: {
    needs_review: AssessmentDiscrepancy[];
    other_review_statuses_count: number;
  };
  scope_notes: string[];
};
export default function CaseDetailPage() {
  const params = useParams();
  const caseId = params.id;

  const [caseData, setCaseData] = useState<Case | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);

  const [loading, setLoading] = useState(true);
  const [documentsLoading, setDocumentsLoading] = useState(true);

  const [error, setError] = useState("");
  const [documentsError, setDocumentsError] = useState("");

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState("");
  const [uploadError, setUploadError] = useState("");

  const [analyzing, setAnalyzing] = useState(false);
  const [analysisResult, setAnalysisResult] =
    useState<AnalysisResult | null>(null);
  const [analysisError, setAnalysisError] = useState("");
  const [timelineData, setTimelineData] =
    useState<TimelineResponse | null>(null);
  const [contradictions, setContradictions] =
    useState<CaseContradiction[]>([]);
  const [contradictionsLoading, setContradictionsLoading] = useState(false);
  const [detectingContradictions, setDetectingContradictions] =
    useState(false);
  const [contradictionsError, setContradictionsError] = useState("");
  const [contradictionsMessage, setContradictionsMessage] = useState("");
  const [strengthAssessment, setStrengthAssessment] =
    useState<CaseStrengthAssessment | null>(null);
  const [strengthAssessmentLoading, setStrengthAssessmentLoading] =
    useState(false);
  const [strengthAssessmentError, setStrengthAssessmentError] = useState("");
  const [lawyerPreparation, setLawyerPreparation] =
    useState<LawyerPreparation | null>(null);
  const [lawyerPreparationLoading, setLawyerPreparationLoading] =
    useState(false);
  const [lawyerPreparationError, setLawyerPreparationError] = useState("");
  const [draftType, setDraftType] = useState("constitutional_petition");
  const [legalDraft, setLegalDraft] = useState<any>(null);
  const [legalDraftLoading, setLegalDraftLoading] = useState(false);
  const [legalDraftError, setLegalDraftError] = useState("");
  const [finalCaseReport, setFinalCaseReport] = useState<any>(null);
  const [finalReportLoading, setFinalReportLoading] = useState(false);
  const [finalReportError, setFinalReportError] = useState("");
  const [finalPdfLoading, setFinalPdfLoading] = useState(false);

  const generateFinalCaseReport = async () => {
    setFinalReportLoading(true);
    setFinalReportError("");
    try {
      const response = await apiFetch(`/cases/${caseId}/final-report`, { method: "GET" });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Failed to generate final case report.");
      }
      setFinalCaseReport(data);
    } catch (err) {
      setFinalReportError(err instanceof Error ? err.message : "Failed to generate final case report.");
    } finally {
      setFinalReportLoading(false);
    }
  };

  const downloadFinalCaseReportPdf = async () => {
    setFinalPdfLoading(true);
    setFinalReportError("");
    try {
      const response = await apiFetch(`/cases/${caseId}/final-report/pdf`, { method: "GET" });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || "Failed to download final report PDF.");
      }
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `case-${caseId}-final-preparation-report.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setFinalReportError(err instanceof Error ? err.message : "Failed to download final report PDF.");
    } finally {
      setFinalPdfLoading(false);
    }
  };

  const generateLegalDraft = async () => {
    setLegalDraftLoading(true);
    setLegalDraftError("");
    try {
      const response = await apiFetch(
        `/cases/${caseId}/legal-draft?draft_type=${encodeURIComponent(draftType)}`,
        { method: "GET" }
      );
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Failed to generate legal draft.");
      }
      setLegalDraft(data);
    } catch (err) {
      setLegalDraftError(
        err instanceof Error ? err.message : "Failed to generate legal draft."
      );
    } finally {
      setLegalDraftLoading(false);
    }
  };

  const timelineEvents: TimelineEvent[] = timelineData
    ? [...timelineData.dated_events, ...timelineData.undated_events]
    : (analysisResult?.events ?? []).map((event, index) => ({
        ...event,
        id: -(index + 1),
        event_order: null,
      }));

  const [researchStarting, setResearchStarting] = useState(false);
  const [judgeName, setJudgeName] = useState("");
  const [researchRun, setResearchRun] = useState<ResearchRun | null>(null);
  const [researchReport, setResearchReport] = useState<ResearchReport | null>(null);
  const [researchError, setResearchError] = useState("");
  const [researchLoading, setResearchLoading] = useState(false);
  const [reviewingPrecedentId, setReviewingPrecedentId] =
    useState<number | null>(null);
  const [precedentReviewError, setPrecedentReviewError] = useState("");
  const [precedentReviewMessage, setPrecedentReviewMessage] = useState("");
  const [precedentReviewNotes, setPrecedentReviewNotes] =
    useState<Record<number, string>>({});
  const [deletingDocumentId, setDeletingDocumentId] =
    useState<number | null>(null);

  const detectContradictions = async () => {
    setDetectingContradictions(true);
    setContradictionsError("");
    setContradictionsMessage("");

    try {
      const response = await apiFetch(
        `/cases/${caseId}/contradictions/detect`,
        { method: "POST" }
      );

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(
          errorData.detail || "Unable to detect contradictions."
        );
      }

      const data: ContradictionsResponse = await response.json();
      setContradictions(data.contradictions || []);
      setContradictionsMessage(
        `${data.newly_detected ?? 0} new discrepancy(ies) detected. ` +
        `${data.total_contradictions} total saved for this analysis.`
      );
    } catch (error) {
      setContradictionsError(
        error instanceof Error
          ? error.message
          : "Unable to detect contradictions."
      );
    } finally {
      setDetectingContradictions(false);
    }
  };

  const loadDocuments = async () => {
    if (!localStorage.getItem("access_token")) {
      setDocumentsError("You are not logged in.");
      setDocumentsLoading(false);
      return;
    }

    try {
      setDocumentsLoading(true);
      setDocumentsError("");

      const response = await apiFetch(
        `/cases/${caseId}/documents`,
        {
          method: "GET",
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Failed to load documents."
        );
      }

      setDocuments(data);
    } catch (err) {
      setDocumentsError(
        err instanceof Error
          ? err.message
          : "Failed to load documents."
      );
    } finally {
      setDocumentsLoading(false);
    }
  };

  useEffect(() => {
    if (!localStorage.getItem("access_token")) {
      setError("You are not logged in.");
      setLoading(false);
      return;
    }

    apiFetch(`/cases/${caseId}`, {
      method: "GET",
    })
      .then(async (response) => {
        const data = await response.json();

        if (!response.ok || data.detail === "Case not found") {
          throw new Error(
            data.detail || "Failed to load case."
          );
        }

        setCaseData(data);
      })
      .catch((err) => {
        setError(
          err instanceof Error
            ? err.message
            : "Something went wrong."
        );
      })
      .finally(() => {
        setLoading(false);
      });

    loadDocuments();
  }, [caseId]);

  const handleUpload = async () => {
    if (!selectedFile) {
      setUploadError("Please select a PDF or DOCX file.");
      return;
    }

    const allowedTypes = [
      "application/pdf",
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ];

    if (!allowedTypes.includes(selectedFile.type)) {
      setUploadError("Only PDF and DOCX files are allowed.");
      return;
    }

    if (!localStorage.getItem("access_token")) {
      setUploadError("You are not logged in.");
      return;
    }

    setUploading(true);
    setUploadMessage("");
    setUploadError("");

    try {
      const formData = new FormData();
      formData.append("file", selectedFile);

      const response = await apiFetch(
        `/cases/${caseId}/documents`,
        {
          method: "POST",
          body: formData,
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Document upload failed."
        );
      }

      setUploadMessage("Document uploaded successfully.");
      setSelectedFile(null);

      await loadDocuments();
    } catch (err) {
      setUploadError(
        err instanceof Error
          ? err.message
          : "Document upload failed."
      );
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteDocument = async (documentId: number) => {
    if (!localStorage.getItem("access_token")) {
      setDocumentsError("You are not logged in.");
      return;
    }

    const confirmed = window.confirm(
      "Are you sure you want to delete this document?"
    );

    if (!confirmed) {
      return;
    }

    setDeletingDocumentId(documentId);
    setDocumentsError("");

    try {
      const response = await apiFetch(
        `/cases/${caseId}/documents/${documentId}`,
        {
          method: "DELETE",
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Failed to delete document."
        );
      }

      await loadDocuments();

      setAnalysisResult(null);
      setAnalysisError("");
    } catch (err) {
      setDocumentsError(
        err instanceof Error
          ? err.message
          : "Failed to delete document."
      );
    } finally {
      setDeletingDocumentId(null);
    }
  };

  const handleAnalyze = async () => {
    if (!localStorage.getItem("access_token")) {
      setAnalysisError("You are not logged in.");
      return;
    }

    setAnalyzing(true);
    setAnalysisError("");
    setAnalysisResult(null);

    try {
      const response = await apiFetch(
        `/cases/${caseId}/analyze`,
        {
          method: "POST",
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Case analysis failed."
        );
      }

      setAnalysisResult(data.result);
    } catch (err) {
      setAnalysisError(
        err instanceof Error
          ? err.message
          : "Case analysis failed."
      );
    } finally {
      setAnalyzing(false);
    }
  };

  const handleStartResearch = async () => {
    if (!localStorage.getItem("access_token")) {
      setResearchError("You are not logged in.");
      return;
    }

    setResearchStarting(true);
    setResearchError("");
    setResearchReport(null);
    setResearchRun(null);

    try {
      const response = await apiFetch(
        `/cases/${caseId}/legal-research`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            research_config: judgeName.trim()
              ? { judge_name: judgeName.trim() }
              : {},
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Failed to start legal research."
        );
      }

      setResearchRun(data);
    } catch (err) {
      setResearchError(
        err instanceof Error
          ? err.message
          : "Failed to start legal research."
      );
    } finally {
      setResearchStarting(false);
    }
  };
  const refreshResearch = async (runId: number) => {
    try {
      const statusResponse = await apiFetch(
        `/legal-research/${runId}/status`,
        { method: "GET" }
      );

      const statusData = await statusResponse.json();

      if (!statusResponse.ok) {
        throw new Error(
          statusData.detail || "Failed to retrieve research status."
        );
      }

      setResearchRun(statusData);

      if (statusData.status === "completed") {
        const reportResponse = await apiFetch(
          `/legal-research/${runId}/report`,
          { method: "GET" }
        );

        const reportData = await reportResponse.json();

        if (!reportResponse.ok) {
          throw new Error(
            reportData.detail || "Failed to retrieve research report."
          );
        }

        setResearchReport(reportData);
      }
    } catch (err) {
      setResearchError(
        err instanceof Error
          ? err.message
          : "Failed to refresh legal research."
      );
    }
  };

  const handlePrecedentReview = async (
    precedentId: number,
    reviewStatus: PrecedentItem["lawyer_review_status"],
    lawyerNotes: string,
    classification?: PrecedentItem["classification"]
  ) => {
    if (!localStorage.getItem("access_token")) {
      setPrecedentReviewError("You are not logged in.");
      return;
    }

    setReviewingPrecedentId(precedentId);
    setPrecedentReviewError("");
    setPrecedentReviewMessage("");

    try {
      const response = await apiFetch(
        `/precedents/${precedentId}/review`,
        {
          method: "PATCH",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            lawyer_review_status: reviewStatus,
            lawyer_notes: lawyerNotes || null,
            ...(classification ? { classification } : {}),
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Failed to update precedent review.");
      }

      setResearchReport((current) =>
        current
          ? {
              ...current,
              precedents: current.precedents.map((precedent) =>
                precedent.id === precedentId ? data : precedent
              ),
            }
          : current
      );

      setPrecedentReviewMessage(
        `Precedent #${precedentId} review saved successfully.`
      );
    } catch (err) {
      setPrecedentReviewError(
        err instanceof Error
          ? err.message
          : "Failed to update precedent review."
      );
    } finally {
      setReviewingPrecedentId(null);
    }
  };

  useEffect(() => {
    let cancelled = false;

    const restoreLatestAnalysis = async () => {
      if (!localStorage.getItem("access_token")) {
        return;
      }

      try {
        const response = await apiFetch(
          `/cases/${caseId}/analysis/latest`,
          { method: "GET" }
        );

        if (response.status === 404) {
          return;
        }

        const data = await response.json();

        if (!response.ok) {
          throw new Error(
            data.detail || "Failed to restore previous case analysis."
          );
        }

        if (!cancelled) {
          setAnalysisResult(data.result);
        }
      } catch (err) {
        if (!cancelled) {
          setAnalysisError(
            err instanceof Error
              ? err.message
              : "Failed to restore previous case analysis."
          );
        }
      }
    };

    void restoreLatestAnalysis();

    return () => {
      cancelled = true;
    };
  }, [caseId]);
  useEffect(() => {
    let cancelled = false;

    setStrengthAssessment(null);
    setStrengthAssessmentError("");

    if (!analysisResult || !localStorage.getItem("access_token")) {
      setStrengthAssessmentLoading(false);
      return;
    }

    const loadStrengthAssessment = async () => {
      setStrengthAssessmentLoading(true);

      try {
        const response = await apiFetch(
          `/cases/${caseId}/strength-assessment`,
          { method: "GET" }
        );

        if (response.status === 404) {
          return;
        }

        const data = await response.json();

        if (!response.ok) {
          throw new Error(
            data.detail || "Failed to load case strength assessment."
          );
        }

        if (!cancelled) {
          setStrengthAssessment(data as CaseStrengthAssessment);
        }
      } catch (err) {
        if (!cancelled) {
          setStrengthAssessmentError(
            err instanceof Error
              ? err.message
              : "Failed to load case strength assessment."
          );
        }
      } finally {
        if (!cancelled) {
          setStrengthAssessmentLoading(false);
        }
      }
    };

    void loadStrengthAssessment();

    return () => {
      cancelled = true;
    };
  }, [caseId, analysisResult]);
  useEffect(() => {
    let cancelled = false;

    setLawyerPreparation(null);
    setLawyerPreparationError("");

    if (!analysisResult || !localStorage.getItem("access_token")) {
      setLawyerPreparationLoading(false);
      return;
    }

    const loadLawyerPreparation = async () => {
      setLawyerPreparationLoading(true);
      try {
        const response = await apiFetch(
          `/cases/${caseId}/lawyer-preparation`,
          { method: "GET" }
        );

        if (response.status === 404) return;

        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.detail || "Failed to load lawyer preparation brief.");
        }

        if (!cancelled) setLawyerPreparation(data as LawyerPreparation);
      } catch (err) {
        if (!cancelled) {
          setLawyerPreparationError(
            err instanceof Error ? err.message : "Failed to load lawyer preparation brief."
          );
        }
      } finally {
        if (!cancelled) setLawyerPreparationLoading(false);
      }
    };

    void loadLawyerPreparation();
    return () => { cancelled = true; };
  }, [caseId, analysisResult]);
  useEffect(() => {
    let cancelled = false;

    setTimelineData(null);

    const loadTimeline = async () => {
      if (!localStorage.getItem("access_token")) {
        return;
      }

      try {
        const response = await apiFetch(
          `/cases/${caseId}/timeline`,
          { method: "GET" }
        );

        if (!response.ok) {
          if (!cancelled) {
            setTimelineData(null);
          }
          return;
        }

        const data: TimelineResponse = await response.json();

        if (!cancelled) {
          setTimelineData(data);
        }
      } catch {
        if (!cancelled) {
          setTimelineData(null);
        }
      }
    };

    void loadTimeline();

    return () => {
      cancelled = true;
    };
  }, [caseId]);

  useEffect(() => {
    let cancelled = false;

    setContradictions([]);
    setContradictionsError("");
    setContradictionsMessage("");

    const loadContradictions = async () => {
      if (!localStorage.getItem("access_token")) {
        return;
      }

      setContradictionsLoading(true);

      try {
        const response = await apiFetch(
          `/cases/${caseId}/contradictions`,
          { method: "GET" }
        );

        if (!response.ok) {
          if (response.status !== 404 && !cancelled) {
            setContradictionsError(
              "Could not load saved contradictions."
            );
          }
          return;
        }

        const data: ContradictionsResponse = await response.json();

        if (!cancelled) {
          setContradictions(data.contradictions || []);
        }
      } catch {
        if (!cancelled) {
          setContradictionsError(
            "Could not load saved contradictions."
          );
        }
      } finally {
        if (!cancelled) {
          setContradictionsLoading(false);
        }
      }
    };

    void loadContradictions();

    return () => {
      cancelled = true;
    };
  }, [caseId]);

  useEffect(() => {
    let cancelled = false;

    const restoreLatestResearch = async () => {
      if (!localStorage.getItem("access_token")) {
        return;
      }

      setResearchLoading(true);
      setResearchError("");

      try {
        const response = await apiFetch(
          `/cases/${caseId}/legal-research/latest`,
          { method: "GET" }
        );

        if (response.status === 404) {
          return;
        }

        const data = await response.json();

        if (!response.ok) {
          throw new Error(
            data.detail || "Failed to restore previous legal research."
          );
        }

        if (cancelled) {
          return;
        }

        setResearchRun(data);
        await refreshResearch(data.id);
      } catch (err) {
        if (!cancelled) {
          setResearchError(
            err instanceof Error
              ? err.message
              : "Failed to restore previous legal research."
          );
        }
      } finally {
        if (!cancelled) {
          setResearchLoading(false);
        }
      }
    };

    void restoreLatestResearch();

    return () => {
      cancelled = true;
    };
  }, [caseId]);

  useEffect(() => {
    if (!researchRun?.id) {
      return;
    }

    if (
      researchRun.status === "completed" ||
      researchRun.status === "failed"
    ) {
      return;
    }

    const intervalId = window.setInterval(() => {
      void refreshResearch(researchRun.id);
    }, 3000);

    return () => window.clearInterval(intervalId);
  }, [researchRun?.id, researchRun?.status]);
  const getStatusClass = (status: string) => {
    const normalizedStatus = status.toLowerCase();

    if (
      normalizedStatus === "completed" ||
      normalizedStatus === "complete"
    ) {
      return "bg-green-100 text-green-700";
    }

    if (
      normalizedStatus === "failed" ||
      normalizedStatus === "error"
    ) {
      return "bg-red-100 text-red-700";
    }

    if (
      normalizedStatus === "processing" ||
      normalizedStatus === "queued" ||
      normalizedStatus === "pending"
    ) {
      return "bg-yellow-100 text-yellow-700";
    }

    return "bg-gray-100 text-gray-700";
  };

  const formatConfidence = (confidence: number | null) => {
    if (confidence === null || confidence === undefined) {
      return "Not available";
    }

    return `${Math.round(confidence * 100)}%`;
  };

  const getConfidenceClass = (confidence: number | null) => {
    if (confidence === null || confidence === undefined) {
      return "bg-gray-100 text-gray-600";
    }

    if (confidence >= 0.8) {
      return "bg-green-100 text-green-700";
    }

    if (confidence >= 0.5) {
      return "bg-yellow-100 text-yellow-700";
    }

    return "bg-red-100 text-red-700";
  };

  const SourceInfo = ({
    sourceDocument,
    sourceSnippet,
    pageNumber,
    confidence,
  }: {
    sourceDocument: string | null;
    sourceSnippet: string | null;
    pageNumber: number | null;
    confidence: number | null;
  }) => {
    return (
      <div className="mt-4 rounded-lg border border-blue-100 bg-blue-50 p-4">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-semibold text-blue-900">
            Source
          </span>

          {sourceDocument ? (
            <span className="rounded-full bg-white px-2.5 py-1 text-blue-800">
              Ã°Å¸â€œâ€ž {sourceDocument}
            </span>
          ) : (
            <span className="rounded-full bg-gray-100 px-2.5 py-1 text-gray-600">
              Document not identified
            </span>
          )}

          {pageNumber !== null && (
            <span className="rounded-full bg-white px-2.5 py-1 text-blue-800">
              Page {pageNumber}
            </span>
          )}

          <span
            className={`rounded-full px-2.5 py-1 font-medium ${getConfidenceClass(
              confidence
            )}`}
          >
            Confidence: {formatConfidence(confidence)}
          </span>
        </div>

        {sourceSnippet && (
          <div className="mt-3">
            <p className="text-xs font-semibold text-blue-900">
              Supporting text
            </p>

            <p className="mt-1 text-sm italic leading-6 text-blue-800">
              Ã¢â‚¬Å“{sourceSnippet}Ã¢â‚¬Â
            </p>
          </div>
        )}
      </div>
    );
  };

  return (
    <main className="min-h-screen bg-gray-100 p-8">
      <div className="mx-auto max-w-6xl">
        <div className="mb-8">
          <button
            type="button"
            onClick={() => {
              window.location.href = "/dashboard";
            }}
            className="mb-4 text-sm font-medium text-blue-600 hover:text-blue-800"
          >
            Ã¢â€ Â Back to Dashboard
          </button>

          <h1 className="text-3xl font-bold text-gray-900">
            Case Details
          </h1>

          <p className="mt-2 text-gray-600">
            Manage case documents and run AI-assisted case
            understanding.
          </p>
        </div>

        {loading && (
          <div className="rounded-xl bg-white p-6 shadow">
            <p className="text-gray-600">Loading case...</p>
          </div>
        )}

        {!loading && error && (
          <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-red-700">
            {error}
          </div>
        )}

        {!loading && !error && caseData && (
          <div className="space-y-6">
            <section className="rounded-xl bg-white p-8 shadow">
              <div className="mb-6 flex items-start justify-between gap-4">
                <div>
                  <p className="mb-2 text-sm font-medium uppercase tracking-wide text-blue-600">
                    Legal Case
                  </p>

                  <h2 className="text-2xl font-bold text-gray-900">
                    {caseData.case_name}
                  </h2>

                  <p className="mt-2 text-gray-500">
                    Case ID: {caseData.case_id}
                  </p>
                </div>

                <span className="rounded-full bg-green-100 px-3 py-1 text-sm font-medium capitalize text-green-700">
                  {caseData.status}
                </span>
              </div>

              <div className="grid gap-6 md:grid-cols-3">
                <div className="rounded-lg bg-gray-50 p-4">
                  <p className="text-sm text-gray-500">
                    Case Number
                  </p>

                  <p className="mt-1 font-medium text-gray-900">
                    {caseData.case_number || "Not provided"}
                  </p>
                </div>

                <div className="rounded-lg bg-gray-50 p-4">
                  <p className="text-sm text-gray-500">
                    Case Type
                  </p>

                  <p className="mt-1 font-medium text-gray-900">
                    {caseData.case_type || "Not provided"}
                  </p>
                </div>

                <div className="rounded-lg bg-gray-50 p-4">
                  <p className="text-sm text-gray-500">
                    Documents
                  </p>

                  <p className="mt-1 font-medium text-gray-900">
                    {documents.length}
                  </p>
                </div>
              </div>
            </section>

            <section className="rounded-xl bg-white p-8 shadow">
              <h2 className="mb-4 text-xl font-semibold text-gray-900">
                Case Description
              </h2>

              <p className="leading-7 text-gray-700">
                {caseData.description ||
                  "No description provided."}
              </p>
            </section>

            <section className="rounded-xl bg-white p-8 shadow">
              <div className="mb-6">
                <h2 className="text-xl font-semibold text-gray-900">
                  Case Documents
                </h2>

                <p className="mt-2 text-gray-600">
                  Upload petitions, FIRs, agreements, notices,
                  written statements, evidence, or other PDF/DOCX
                  case materials.
                </p>
              </div>

              <div className="rounded-xl border-2 border-dashed border-gray-300 bg-gray-50 p-6">
                <label className="mb-3 block text-sm font-medium text-gray-700">
                  Select Document
                </label>

                {/* Custom Gray File Chooser */}
                <div className="flex w-full items-center rounded-lg border border-gray-300 bg-gray-200 p-1">
                  <label
                    htmlFor="case-document-upload"
                    className="cursor-pointer rounded-md bg-gray-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-gray-700"
                  >
                    Choose File
                  </label>

                  <input
                    id="case-document-upload"
                    type="file"
                    accept=".pdf,.docx"
                    onChange={(event) => {
                      const file =
                        event.target.files?.[0] || null;

                      setSelectedFile(file);
                      setUploadMessage("");
                      setUploadError("");
                    }}
                    className="hidden"
                  />

                  <span className="ml-3 truncate px-2 text-sm text-gray-600">
                    {selectedFile
                      ? selectedFile.name
                      : "No file chosen"}
                  </span>
                </div>

                {selectedFile && (
                  <p className="mt-3 text-sm text-gray-600">
                    Selected:{" "}
                    <span className="font-medium text-gray-900">
                      {selectedFile.name}
                    </span>
                  </p>
                )}

                <button
                  type="button"
                  onClick={handleUpload}
                  disabled={uploading || !selectedFile}
                  className="mt-5 rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-medium text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-gray-400"
                >
                  {uploading
                    ? "Uploading..."
                    : "Upload Document"}
                </button>

                {uploadMessage && (
                  <div className="mt-4 rounded-lg border border-green-200 bg-green-50 p-4 text-sm text-green-700">
                    {uploadMessage}
                  </div>
                )}

                {uploadError && (
                  <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                    {uploadError}
                  </div>
                )}
              </div>

              <div className="mt-8">
                <h3 className="mb-4 text-lg font-semibold text-gray-900">
                  Uploaded Documents
                </h3>

                {documentsLoading && (
                  <p className="text-sm text-gray-500">
                    Loading documents...
                  </p>
                )}

                {!documentsLoading && documentsError && (
                  <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                    {documentsError}
                  </div>
                )}

                {!documentsLoading &&
                  !documentsError &&
                  documents.length === 0 && (
                    <div className="rounded-lg border border-gray-200 bg-gray-50 p-5 text-sm text-gray-500">
                      No documents uploaded yet.
                    </div>
                  )}

                {!documentsLoading &&
                  !documentsError &&
                  documents.length > 0 && (
                    <div className="space-y-3">
                      {documents.map((document) => (
                        <div
                          key={document.id}
                          className="rounded-xl border border-gray-200 bg-white p-5"
                        >
                          <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
                            <div>
                              <p className="font-medium text-gray-900">
                                Ã°Å¸â€œâ€ž {document.filename}
                              </p>

                              <div className="mt-2 space-y-1 text-sm text-gray-500">
                                <p>
                                  Type:{" "}
                                  {document.file_type.toUpperCase()}
                                </p>

                                {document.page_count !== null && (
                                  <p>
                                    Pages:{" "}
                                    {document.page_count}
                                  </p>
                                )}

                                {document.uploaded_at && (
                                  <p>
                                    Uploaded:{" "}
                                    {new Date(
                                      document.uploaded_at
                                    ).toLocaleString()}
                                  </p>
                                )}
                              </div>
                            </div>

                            <div className="flex items-center gap-3">
                              <span
                                className={`inline-block rounded-full px-3 py-1 text-sm font-medium capitalize ${getStatusClass(
                                  document.processing_status
                                )}`}
                              >
                                {document.processing_status}
                              </span>

                              <button
                                type="button"
                                onClick={() =>
                                  handleDeleteDocument(
                                    document.id
                                  )
                                }
                                disabled={
                                  deletingDocumentId ===
                                  document.id
                                }
                                className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:cursor-not-allowed disabled:bg-gray-400"
                              >
                                {deletingDocumentId ===
                                document.id
                                  ? "Deleting..."
                                  : "Delete"}
                              </button>
                            </div>
                          </div>

                          {document.processing_job_status && (
                            <p className="mt-3 text-xs text-gray-500">
                              Processing job:{" "}
                              {document.processing_job_status}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
              </div>
            </section>

            <section className="rounded-xl bg-white p-8 shadow">
              <div className="mb-6">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-purple-100 text-lg">
                    AI
                  </div>

                  <div>
                    <h2 className="text-xl font-semibold text-gray-900">
                      AI Case Understanding
                    </h2>

                    <p className="text-sm text-gray-500">
                      Phase 1 Ã¢â‚¬â€ Case Understanding
                    </p>
                  </div>
                </div>

                <p className="mt-4 text-gray-600">
                  Analyze uploaded case documents to extract the
                  factual summary, parties, facts, timeline, and
                  claims. Each extracted item is linked to its
                  source document where available.
                </p>
              </div>

              <button
                type="button"
                onClick={handleAnalyze}
                disabled={
                  analyzing ||
                  documents.length === 0
                }
                className="rounded-lg bg-purple-600 px-6 py-3 text-sm font-medium text-white transition hover:bg-purple-700 disabled:cursor-not-allowed disabled:bg-gray-400"
              >
                {analyzing
                  ? "Analyzing Case..."
                  : "Analyze Case with AI"}
              </button>

              {documents.length === 0 && (
                <p className="mt-3 text-sm text-gray-500">
                  Upload a case document before running AI
                  analysis.
                </p>
              )}

              {analysisError && (
                <div className="mt-5 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                  {analysisError}
                </div>
              )}

              {analyzing && (
                <div className="mt-6 rounded-xl border border-purple-200 bg-purple-50 p-5">
                  <div className="flex items-center gap-3">
                    <div className="h-5 w-5 animate-spin rounded-full border-2 border-purple-300 border-t-purple-700" />

                    <div>
                      <p className="font-medium text-purple-900">
                        AI is analyzing the case...
                      </p>

                      <p className="mt-1 text-sm text-purple-700">
                        Extracting parties, facts, events and
                        claims from the uploaded documents.
                      </p>
                    </div>
                  </div>
                </div>
              )}

              {analysisResult && (
                <div className="mt-8 space-y-8">
                  <div className="border-b border-gray-200 pb-6">
                    <div className="mb-3 flex items-center justify-between">
                      <h3 className="text-lg font-semibold text-gray-900">
                        Case Summary
                      </h3>

                      <span className="rounded-full bg-green-100 px-3 py-1 text-xs font-medium text-green-700">
                        AI Generated
                      </span>
                    </div>

                    <div className="rounded-xl border border-gray-200 bg-gray-50 p-6">
                      <p className="leading-7 text-gray-700">
                        {analysisResult.summary}
                      </p>
                    </div>
                  </div>

                  <div>
                    <div className="mb-4 flex items-center justify-between">
                      <h3 className="text-lg font-semibold text-gray-900">
                        Parties
                      </h3>

                      <span className="rounded-full bg-gray-100 px-3 py-1 text-xs font-medium text-gray-600">
                        {analysisResult.parties.length} identified
                      </span>
                    </div>

                    {analysisResult.parties.length === 0 ? (
                      <p className="text-sm text-gray-500">
                        No parties identified.
                      </p>
                    ) : (
                      <div className="grid gap-4 md:grid-cols-2">
                        {analysisResult.parties.map(
                          (party, index) => (
                            <div
                              key={index}
                              className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm"
                            >
                              <div className="flex items-start justify-between gap-3">
                                <p className="font-semibold text-gray-900">
                                  {party.name}
                                </p>

                                <span className="rounded-full bg-blue-100 px-2.5 py-1 text-xs font-medium capitalize text-blue-700">
                                  {party.role ||
                                    "Other"}
                                </span>
                              </div>

                              <SourceInfo
                                sourceDocument={
                                  party.source_document
                                }
                                sourceSnippet={
                                  party.source_snippet
                                }
                                pageNumber={
                                  party.page_number
                                }
                                confidence={
                                  party.confidence
                                }
                              />
                            </div>
                          )
                        )}
                      </div>
                    )}
                  </div>

                  <div>
                    <div className="mb-4 flex items-center justify-between">
                      <h3 className="text-lg font-semibold text-gray-900">
                        Key Facts
                      </h3>

                      <span className="rounded-full bg-gray-100 px-3 py-1 text-xs font-medium text-gray-600">
                        {analysisResult.facts.length} identified
                      </span>
                    </div>

                    {analysisResult.facts.length === 0 ? (
                      <p className="text-sm text-gray-500">
                        No facts identified.
                      </p>
                    ) : (
                      <div className="space-y-4">
                        {analysisResult.facts.map(
                          (fact, index) => (
                            <div
                              key={index}
                              className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm"
                            >
                              <div className="flex gap-4">
                                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-blue-100 text-sm font-bold text-blue-700">
                                  {index + 1}
                                </div>

                                <div className="min-w-0 flex-1">
                                  <p className="leading-7 text-gray-700">
                                    {fact.fact_text}
                                  </p>

                                  <SourceInfo
                                    sourceDocument={
                                      fact.source_document
                                    }
                                    sourceSnippet={
                                      fact.source_snippet
                                    }
                                    pageNumber={
                                      fact.page_number
                                    }
                                    confidence={
                                      fact.confidence
                                    }
                                  />
                                </div>
                              </div>
                            </div>
                          )
                        )}
                      </div>
                    )}
                  </div>

                  <div>
                    <div className="mb-4 flex items-center justify-between">
                      <h3 className="text-lg font-semibold text-gray-900">
                        Events / Timeline
                      </h3>

                      <span className="rounded-full bg-gray-100 px-3 py-1 text-xs font-medium text-gray-600">
                        {timelineEvents.length} events
                      </span>
                    </div>

                    {timelineEvents.length === 0 ? (
                      <p className="text-sm text-gray-500">
                        No events identified.
                      </p>
                    ) : (
                      <div className="relative space-y-4 border-l-2 border-blue-200 pl-6">
                        {timelineEvents.map(
                          (event, index) => (
                            <div
                              key={event.id}
                              className="relative rounded-xl border border-gray-200 bg-white p-5 shadow-sm"
                            >
                              <div className="absolute -left-[34px] top-6 h-4 w-4 rounded-full border-4 border-white bg-blue-500" />

                              <p className="text-sm font-semibold text-blue-700">
                                {event.event_date ||
                                  "Date not specified"}
                              </p>

                              <p className="mt-2 leading-7 text-gray-700">
                                {event.event_description}
                              </p>

                              <SourceInfo
                                sourceDocument={
                                  event.source_document
                                }
                                sourceSnippet={
                                  event.source_snippet
                                }
                                pageNumber={
                                  event.page_number
                                }
                                confidence={
                                  event.confidence
                                }
                              />
                            </div>
                          )
                        )}
                      </div>
                    )}
                  </div>

                  <div className="rounded-xl border border-amber-200 bg-white p-5">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <h3 className="text-lg font-semibold text-gray-900">
                          Contradiction Detection
                        </h3>
                        <p className="mt-1 text-sm text-gray-600">
                          Compare extracted facts and events to identify possible
                          date or numerical discrepancies.
                        </p>
                      </div>

                      <button
                        type="button"
                        onClick={detectContradictions}
                        disabled={detectingContradictions || contradictionsLoading}
                        className="rounded-lg bg-amber-600 px-4 py-2 text-sm font-medium text-white hover:bg-amber-700 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {detectingContradictions
                          ? "Detecting..."
                          : "Detect Contradictions"}
                      </button>
                    </div>

                    <div className="mt-4 flex flex-wrap items-center gap-2 text-sm">
                      <span className="rounded-full bg-amber-100 px-3 py-1 font-medium text-amber-800">
                        {contradictions.length} possible discrepancy(ies)
                      </span>
                      <span className="rounded-full bg-gray-100 px-3 py-1 text-gray-600">
                        Requires lawyer review
                      </span>
                    </div>

                    {contradictionsLoading && (
                      <p className="mt-4 text-sm text-gray-500">
                        Loading saved contradictions...
                      </p>
                    )}

                    {contradictionsError && (
                      <p className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">
                        {contradictionsError}
                      </p>
                    )}

                    {contradictionsMessage && (
                      <p className="mt-4 rounded-lg bg-green-50 p-3 text-sm text-green-700">
                        {contradictionsMessage}
                      </p>
                    )}

                    {!contradictionsLoading && contradictions.length === 0 && (
                      <p className="mt-4 text-sm text-gray-500">
                        No saved discrepancies yet. Run detection to compare
                        extracted evidence from this case.
                      </p>
                    )}

                    <div className="mt-4 space-y-4">
                      {contradictions.map((item) => (
                        <div
                          key={item.id}
                          className="rounded-lg border border-gray-200 p-4"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <h4 className="font-semibold capitalize text-gray-900">
                              {item.conflict_type.replaceAll("_", " ")}
                            </h4>
                            <div className="flex flex-wrap gap-2 text-xs">
                              <span className="rounded-full bg-amber-100 px-3 py-1 font-medium text-amber-800">
                                {item.review_status.replaceAll("_", " ")}
                              </span>
                              <span className="rounded-full bg-gray-100 px-3 py-1 text-gray-700">
                                Severity: {item.severity}
                              </span>
                            </div>
                          </div>

                          <div className="mt-4 grid gap-3 md:grid-cols-2">
                            {[
                              { label: "Evidence A", source: item.source_a },
                              { label: "Evidence B", source: item.source_b },
                            ].map(({ label, source }) => (
                              <div
                                key={label}
                                className="rounded-lg bg-gray-50 p-3"
                              >
                                <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                                  {label} ? {source.type}
                                </p>
                                <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-gray-800">
                                  {source.text}
                                </p>
                                <p className="mt-2 text-xs text-gray-600">
                                  <strong>Document:</strong>{" "}
                                  {source.document_name || "Not available"}
                                </p>
                                <p className="mt-1 text-xs text-gray-600">
                                  <strong>Page:</strong>{" "}
                                  {source.page_number ?? "Not available"}
                                </p>
                                {source.snippet && (
                                  <p className="mt-2 whitespace-pre-wrap border-l-2 border-gray-300 pl-3 text-xs leading-5 text-gray-600">
                                    {source.snippet}
                                  </p>
                                )}
                              </div>
                            ))}
                          </div>

                          <div className="mt-3 rounded-lg border border-amber-100 bg-amber-50 p-3">
                            <p className="text-sm font-medium text-amber-900">
                              Why this was flagged
                            </p>
                            <p className="mt-1 text-sm leading-6 text-amber-900">
                              {item.explanation}
                            </p>
                          </div>

                          <p className="mt-2 text-xs text-gray-500">
                            Confidence:{" "}
                            {item.confidence == null
                              ? "Not available"
                              : `${(item.confidence * 100).toFixed(1)}%`}
                            {" ? "}This is a possible discrepancy, not a
                            confirmed contradiction. Verify both original
                            sources before relying on it.
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>

                  <section className="rounded-xl border border-indigo-200 bg-white p-6 shadow-sm">
                    <div className="mb-5">
                      <h3 className="text-lg font-semibold text-gray-900">
                        Case Strength &amp; Risk Assessment
                      </h3>
                      <p className="mt-1 text-sm text-gray-600">
                        Preliminary evidence and legal research assessment based on saved case records.
                      </p>
                    </div>

                    {strengthAssessmentLoading && (
                      <p className="text-sm text-gray-500">
                        Loading case strength assessment...
                      </p>
                    )}

                    {strengthAssessmentError && (
                      <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
                        {strengthAssessmentError}
                      </p>
                    )}

                    {!strengthAssessmentLoading && !strengthAssessmentError && !strengthAssessment && (
                      <p className="text-sm text-gray-500">
                        No assessment is currently available for this analysis.
                      </p>
                    )}

                    {strengthAssessment && (
                      <div className="space-y-6">
                        <div className="rounded-lg border border-indigo-100 bg-indigo-50 p-4">
                          <p className="text-xs font-semibold uppercase tracking-wide text-indigo-700">
                            Preliminary assessment
                          </p>
                          <h4 className="mt-1 text-xl font-bold text-indigo-950">
                            {strengthAssessment.overall_rating}
                          </h4>
                          <p className="mt-2 text-sm leading-6 text-indigo-900">
                            {strengthAssessment.overall_reason}
                          </p>
                          <p className="mt-2 text-xs text-indigo-700">
                            Analysis run #{strengthAssessment.analysis_run_id}
                          </p>
                        </div>

                        <div>
                          <h4 className="mb-3 font-semibold text-gray-900">
                            Assessment indicators
                          </h4>
                          <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
                            {([
                              ["Facts", strengthAssessment.counts.facts],
                              ["Traceable facts", strengthAssessment.counts.traceable_facts],
                              ["Facts needing source review", strengthAssessment.counts.facts_needing_source_review],
                              ["Claims / defences", strengthAssessment.counts.claims_and_defences],
                              ["Legal issues", strengthAssessment.counts.legal_issues],
                              ["Case-wide authorities", strengthAssessment.counts.case_wide_authorities],
                              ["Verified authorities", strengthAssessment.counts.verified_authorities],
                              ["Authorities needing verification", strengthAssessment.counts.authorities_needing_verification],
                              ["Reviewed supporting precedents", strengthAssessment.counts.supporting_precedents],
                              ["Reviewed adverse precedents", strengthAssessment.counts.adverse_precedents],
                              ["Pending precedents", strengthAssessment.counts.pending_precedents],
                              ["Possible discrepancies to review", strengthAssessment.counts.possible_discrepancies_needing_review],
                            ] as [string, number][]).map(([label, value]) => (
                              <div key={label} className="rounded-lg border border-gray-200 p-3">
                                <p className="text-2xl font-semibold tabular-nums text-gray-900">
                                  {value}
                                </p>
                                <p className="mt-1 text-xs leading-5 text-gray-600">
                                  {label}
                                </p>
                              </div>
                            ))}
                          </div>
                        </div>

                        {[
                          { title: "Strength indicators", items: strengthAssessment.strengths },
                          { title: "Weakness indicators", items: strengthAssessment.weaknesses },
                          { title: "Evidence gaps", items: strengthAssessment.evidence_gaps },
                          { title: "Identified risks", items: strengthAssessment.risks },
                        ].map((group) => (
                          <div key={group.title}>
                            <h4 className="mb-2 font-semibold text-gray-900">
                              {group.title}
                            </h4>
                            {group.items.length === 0 ? (
                              <p className="text-sm text-gray-500">None identified in this assessment.</p>
                            ) : (
                              <div className="space-y-2">
                                {group.items.map((item, index) => (
                                  <div key={`${item.type}-${index}`} className="rounded-lg border border-gray-200 p-3">
                                    <p className="text-sm font-medium capitalize text-gray-900">
                                      {item.type.replaceAll("_", " ")}
                                      {item.count !== undefined ? ` (${item.count})` : ""}
                                    </p>
                                    <p className="mt-1 text-sm leading-6 text-gray-600">
                                      {item.detail}
                                    </p>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        ))}

                        <div>
                          <h4 className="mb-2 font-semibold text-gray-900">
                            Legal issues in latest analysis
                          </h4>
                          {strengthAssessment.legal_issues.length === 0 ? (
                            <p className="text-sm text-gray-500">No legal issues recorded.</p>
                          ) : (
                            <ul className="space-y-2">
                              {strengthAssessment.legal_issues.map((issue) => (
                                <li key={issue.id} className="rounded-lg border border-gray-200 p-3">
                                  <p className="text-sm font-medium text-gray-900">{issue.title}</p>
                                  {issue.question && (
                                    <p className="mt-1 text-sm text-gray-600">{issue.question}</p>
                                  )}
                                  <p className="mt-1 text-xs text-gray-500">
                                    Priority: {issue.priority || "Not specified"} Â· Status: {issue.status || "Not specified"}
                                  </p>
                                </li>
                              ))}
                            </ul>
                          )}
                        </div>

                        <div>
                          <h4 className="mb-3 font-semibold text-gray-900">
                            Lawyer-reviewed precedent summary
                          </h4>
                          {([
                            ["Supporting", strengthAssessment.precedent_review.supporting],
                            ["Adverse", strengthAssessment.precedent_review.adverse],
                            ["Distinguishable", strengthAssessment.precedent_review.distinguishable],
                            ["Pending lawyer review", strengthAssessment.precedent_review.pending],
                            ["Rejected (excluded)", strengthAssessment.precedent_review.rejected_excluded],
                          ] as [string, AssessmentPrecedent[]][]).map(([label, items]) => (
                            <div key={label} className="mb-3 rounded-lg border border-gray-200 p-3">
                              <p className="text-sm font-semibold text-gray-800">
                                {label} ({items.length})
                              </p>
                              {items.length > 0 && (
                                <ul className="mt-2 space-y-2">
                                  {items.map((item) => (
                                    <li key={item.precedent_id} className="text-sm text-gray-700">
                                      <p className="font-medium">
                                        {item.judgment_title || "Untitled judgment"}
                                      </p>
                                      <p className="text-xs text-gray-500">
                                        {item.citation || "Citation unavailable"} Â· {item.court || "Court unspecified"}
                                      </p>
                                      {item.reasoning && (
                                        <p className="mt-1 text-sm text-gray-600">{item.reasoning}</p>
                                      )}
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </div>
                          ))}
                        </div>

                        <div>
                          <h4 className="mb-2 font-semibold text-gray-900">
                            Possible discrepancies requiring review
                          </h4>
                          {strengthAssessment.contradiction_review.needs_review.length === 0 ? (
                            <p className="text-sm text-gray-500">No unresolved possible discrepancies in this assessment.</p>
                          ) : (
                            <ul className="space-y-2">
                              {strengthAssessment.contradiction_review.needs_review.map((item) => (
                                <li key={item.id} className="rounded-lg border border-amber-200 bg-amber-50 p-3">
                                  <p className="text-sm font-semibold capitalize text-amber-900">
                                    {item.conflict_type.replaceAll("_", " ")} Â· {item.severity}
                                  </p>
                                  <p className="mt-1 text-sm text-amber-900">{item.explanation}</p>
                                  <p className="mt-1 text-xs text-amber-800">
                                    Status: {item.review_status} â€” not a confirmed contradiction.
                                  </p>
                                </li>
                              ))}
                            </ul>
                          )}
                        </div>

                        <div className="rounded-lg bg-gray-50 p-4">
                          <h4 className="font-semibold text-gray-900">Assessment scope and limitations</h4>
                          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-5 text-gray-600">
                            {strengthAssessment.scope_notes.map((note, index) => (
                              <li key={index}>{note}</li>
                            ))}
                          </ul>
                        </div>

                        <p className="text-xs leading-5 text-gray-500">
                          Decision-support only. This is not a final legal opinion or a prediction of case outcome. A qualified lawyer must review the underlying evidence, authorities and judgments.
                        </p>
                      </div>
                    )}
                  </section>
                  <section className="rounded-xl border border-sky-200 bg-white p-6 shadow-sm">
                    <div className="mb-5">
                      <h3 className="text-lg font-semibold text-gray-900">Lawyer Preparation Assistant</h3>
                      <p className="mt-1 text-sm text-gray-600">Hearing preparation brief based on saved case analysis and research records.</p>
                    </div>
                    {lawyerPreparationLoading && <p className="text-sm text-gray-500">Loading lawyer preparation brief...</p>}
                    {lawyerPreparationError && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{lawyerPreparationError}</p>}
                    {!lawyerPreparationLoading && !lawyerPreparationError && !lawyerPreparation && (
                      <p className="text-sm text-gray-500">No preparation brief is currently available for this analysis.</p>
                    )}
                    {lawyerPreparation && (
                      <div className="space-y-5">
                        <div className="rounded-lg border border-sky-100 bg-sky-50 p-4">
                          <p className="text-xs font-semibold uppercase tracking-wide text-sky-700">Hearing preparation brief</p>
                          <p className="mt-1 text-xs text-sky-800">Analysis run #{lawyerPreparation.analysis_run_id}</p>
                          <pre className="mt-3 whitespace-pre-wrap break-words text-sm leading-6 text-gray-800">{JSON.stringify(lawyerPreparation.summary, null, 2)}</pre>
                        </div>
                        <div>
                          <h4 className="mb-3 font-semibold text-gray-900">Preparation indicators</h4>
                          <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
                            {Object.entries(lawyerPreparation.counts).map(([label, value]) => (
                              <div key={label} className="rounded-lg border border-gray-200 p-3">
                                <p className="text-2xl font-semibold tabular-nums text-gray-900">{value}</p>
                                <p className="mt-1 text-xs text-gray-600">{label.replaceAll("_", " ")}</p>
                              </div>
                            ))}
                          </div>
                        </div>
                        {([
                          ["Legal issues", lawyerPreparation.legal_issues],
                          ["Facts for hearing", lawyerPreparation.facts_for_hearing],
                          ["Claims and defences", lawyerPreparation.claims_and_defences],
                          ["Case chronology", lawyerPreparation.chronology],
                          ["Questions for counsel", lawyerPreparation.questions_for_counsel],
                          ["Oral submission preparation prompts", lawyerPreparation.oral_submission_preparation],
                          ["Precedent review", lawyerPreparation.precedent_review],
                          ["Evidence and verification checklist", lawyerPreparation.evidence_and_verification_checklist],
                          ["Possible discrepancies", lawyerPreparation.possible_discrepancies],
                          ["Hearing checklist", lawyerPreparation.hearing_checklist],
                          ["Scope and limitations", lawyerPreparation.scope_notes],
                        ] as [string, unknown][]).map(([title, value]) => (
                          <div key={title}>
                            <h4 className="mb-2 font-semibold text-gray-900">{title}</h4>
                            <pre className="max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-gray-200 bg-gray-50 p-3 text-xs leading-5 text-gray-700">{JSON.stringify(value, null, 2)}</pre>
                          </div>
                        ))}
                        <p className="text-xs leading-5 text-gray-500">Decision-support only. These preparation prompts are not verified legal arguments or a final legal opinion. Counsel must verify facts, source documents, statutes and judgments before use.</p>
                      </div>
                    )}
                  </section>
                  <section className="rounded-xl border border-indigo-200 bg-white p-6 shadow-sm">
                    <div className="mb-5">
                      <h3 className="text-lg font-semibold text-gray-900">Legal Drafting Assistant</h3>
                      <p className="mt-1 text-sm text-gray-600">
                        Generate an editable working draft from saved case records. No draft is saved automatically.
                      </p>
                    </div>

                    <div className="flex flex-col gap-3 sm:flex-row">
                      <select
                        value={draftType}
                        onChange={(event) => setDraftType(event.target.value)}
                        className="min-h-11 flex-1 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900"
                      >
                        <option value="constitutional_petition">Constitutional Petition</option>
                        <option value="written_reply">Written Reply</option>
                        <option value="legal_application">Legal Application</option>
                        <option value="legal_notice">Legal Notice</option>
                      </select>
                      <button
                        type="button"
                        onClick={generateLegalDraft}
                        disabled={legalDraftLoading}
                        className="rounded-lg bg-indigo-600 px-5 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {legalDraftLoading ? "Generating..." : "Generate Draft"}
                      </button>
                    </div>

                    {legalDraftError && (
                      <p className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">{legalDraftError}</p>
                    )}

                    {legalDraft && (
                      <div className="mt-5 space-y-4">
                        <div className="rounded-lg bg-indigo-50 p-4">
                          <p className="font-semibold text-indigo-900">{legalDraft.draft_title}</p>
                          <p className="mt-1 text-xs text-indigo-800">
                            Analysis run #{legalDraft.analysis_run_id} ? Editable working draft ? Not persisted
                          </p>
                          <p className="mt-2 text-xs text-indigo-800">
                            {Object.entries(legalDraft.counts || {}).map(([key, value]) => `${key.replaceAll("_", " ")}: ${value}`).join(" ? ")}
                          </p>
                        </div>

                        <label className="block text-sm font-semibold text-gray-800" htmlFor="legal-draft-editor">
                          Draft text (editable)
                        </label>
                        <textarea
                          id="legal-draft-editor"
                          value={legalDraft.draft_text || ""}
                          onChange={(event) =>
                            setLegalDraft({ ...legalDraft, draft_text: event.target.value })
                          }
                          rows={24}
                          className="w-full rounded-lg border border-gray-300 bg-white p-4 font-mono text-sm leading-6 text-gray-900"
                        />

                        {Array.isArray(legalDraft.warnings) && legalDraft.warnings.length > 0 && (
                          <div className="rounded-lg border border-amber-200 bg-amber-50 p-4">
                            <p className="font-semibold text-amber-900">Verification warnings</p>
                            <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-5 text-amber-800">
                              {legalDraft.warnings.map((warning: string, index: number) => (
                                <li key={index}>{warning}</li>
                              ))}
                            </ul>
                          </div>
                        )}

                        <p className="text-xs leading-5 text-gray-500">
                          This is a preliminary template, not legal advice or a filing-ready pleading. Verify every fact, statute, amendment and authority, and have qualified counsel review it before use.
                        </p>
                      </div>
                    )}
                  </section>
                  <section className="mb-6 rounded-xl border border-emerald-200 bg-white p-6 shadow-sm">
  <h3 className="text-lg font-semibold text-gray-900">Final Case Preparation Report</h3>
  <p className="mt-1 text-sm text-gray-600">
    Consolidated case assessment, lawyer preparation, chronology, discrepancies and working draft.
  </p>
  <div className="mt-4 flex flex-wrap gap-3">
    <button type="button" onClick={generateFinalCaseReport} disabled={finalReportLoading}
      className="rounded-lg bg-emerald-600 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60">
      {finalReportLoading ? "Generating..." : "Generate Final Report"}
    </button>
    <button type="button" onClick={downloadFinalCaseReportPdf} disabled={finalPdfLoading}
      className="rounded-lg border border-emerald-600 px-5 py-2 text-sm font-semibold text-emerald-700 hover:bg-emerald-50 disabled:opacity-60">
      {finalPdfLoading ? "Preparing PDF..." : "Download PDF"}
    </button>
  </div>
  {finalReportError && <p className="mt-3 text-sm text-red-700">{finalReportError}</p>}
  {finalCaseReport && (
    <div className="mt-4 rounded-lg border border-gray-200 bg-gray-50 p-4">
      <p className="font-semibold text-gray-900">{finalCaseReport.case_name || "Final case report"}</p>
      <p className="mt-1 text-xs text-gray-600">
        Analysis run #{finalCaseReport.analysis_run_id} · {finalCaseReport.timeline?.length || 0} timeline events · {finalCaseReport.possible_discrepancies?.length || 0} possible discrepancies
      </p>
      <p className="mt-2 text-sm text-gray-700">Report generated. Use Download PDF to save the complete report.</p>
      <p className="mt-2 text-xs text-amber-800">Preliminary AI-assisted preparation only. Verify facts, laws and authorities; qualified counsel must review before court use.</p>
    </div>
  )}
</section>
<div>
                    <div className="mb-4 flex items-center justify-between">
                      <h3 className="text-lg font-semibold text-gray-900">
                        Claims / Defences
                      </h3>

                      <span className="rounded-full bg-gray-100 px-3 py-1 text-xs font-medium text-gray-600">
                        {analysisResult.claims.length} identified
                      </span>
                    </div>

                    {analysisResult.claims.length === 0 ? (
                      <p className="text-sm text-gray-500">
                        No claims or defences identified.
                      </p>
                    ) : (
                      <div className="space-y-4">
                        {analysisResult.claims.map(
                          (claim, index) => (
                            <div
                              key={index}
                              className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm"
                            >
                              <div className="flex items-start gap-3">
                                <span className="rounded-full bg-purple-100 px-3 py-1 text-xs font-medium capitalize text-purple-700">
                                  {claim.claim_type ||
                                    "Other"}
                                </span>

                                <p className="flex-1 leading-7 text-gray-700">
                                  {claim.claim_text}
                                </p>
                              </div>

                              <SourceInfo
                                sourceDocument={
                                  claim.source_document
                                }
                                sourceSnippet={
                                  claim.source_snippet
                                }
                                pageNumber={
                                  claim.page_number
                                }
                                confidence={
                                  claim.confidence
                                }
                              />
                            </div>
                          )
                        )}
                      </div>
                    )}
                  </div>

                  <div className="rounded-xl border border-indigo-200 bg-white p-5">
                <div className="mb-4">
                  <h4 className="font-semibold text-gray-900">
                    Lawyer Precedent Review
                  </h4>
                  <p className="mt-1 text-sm text-gray-600">
                    Review AI-identified precedents before relying on them in
                    case preparation.
                  </p>
                </div>

                {precedentReviewError && (
                  <p className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">
                    {precedentReviewError}
                  </p>
                )}

                {precedentReviewMessage && (
                  <p className="mb-3 rounded-lg bg-green-50 p-3 text-sm text-green-700">
                    {precedentReviewMessage}
                  </p>
                )}

                {!researchReport || researchReport.precedents.length === 0 ? (
                  <p className="text-sm text-gray-500">
                    No saved precedents are available for lawyer review.
                  </p>
                ) : (
                  <div className="space-y-4">
                    {researchReport.precedents.map((precedent) => {
                      const judgment = researchReport.judgments.find(
                        (item) => item.id === precedent.judgment_id
                      );
                      const issue = researchReport.legal_issues.find(
                        (item) => item.id === precedent.legal_issue_id
                      );
                      const isReviewing =
                        reviewingPrecedentId === precedent.id;

                      return (
                        <div
                          key={precedent.id}
                          className="rounded-lg border border-gray-200 p-4"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <h5 className="font-semibold text-gray-900">
                              Precedent #{precedent.id}
                            </h5>
                            <span className="rounded-full bg-gray-100 px-3 py-1 text-xs font-medium text-gray-700">
                              Review: {precedent.lawyer_review_status}
                            </span>
                          </div>

                          <div className="mt-3 space-y-2 text-sm text-gray-700">
                            <p>
                              <strong>Judgment:</strong>{" "}
                              {judgment?.title || "Title unavailable"}
                              {judgment?.citation
                                ? ` (${judgment.citation})`
                                : ""}
                            </p>
                            <p>
                              <strong>Court:</strong>{" "}
                              {judgment?.court || "Not specified"}
                            </p>
                            <p>
                              <strong>Related legal issue:</strong>{" "}
                              {issue?.title || "Issue information unavailable"}
                            </p>
                            <p>
                              <strong>Classification:</strong>{" "}
                              {precedent.classification}
                            </p>
                            <p>
                              <strong>Reasoning:</strong>{" "}
                              {precedent.reasoning || "No reasoning provided"}
                            </p>
                            <p>
                              <strong>Confidence:</strong>{" "}
                              {precedent.confidence == null
                                ? "Not available"
                                : `${(precedent.confidence * 100).toFixed(1)}%`}
                            </p>
                            <p>
                              <strong>Fact similarity:</strong>{" "}
                              {precedent.fact_similarity == null
                                ? "Not available"
                                : `${precedent.fact_similarity}%`}
                            </p>
                            <p>
                              <strong>Issue similarity:</strong>{" "}
                              {precedent.issue_similarity == null
                                ? "Not available"
                                : `${precedent.issue_similarity}%`}
                            </p>
                            {judgment?.source_url && (
                              <a
                                href={judgment.source_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-block text-blue-700 hover:underline"
                              >
                                Open judgment source
                              </a>
                            )}
                          </div>

                          <label
                            htmlFor={`precedent-notes-${precedent.id}`}
                            className="mt-4 block text-sm font-medium text-gray-700"
                          >
                            Lawyer review notes
                          </label>
                          <textarea
                            id={`precedent-notes-${precedent.id}`}
                            rows={3}
                            value={
                              precedentReviewNotes[precedent.id] ??
                              precedent.lawyer_notes ??
                              ""
                            }
                            onChange={(event) =>
                              setPrecedentReviewNotes((current) => ({
                                ...current,
                                [precedent.id]: event.target.value,
                              }))
                            }
                            placeholder="Add your review observations..."
                            className="mt-1 w-full rounded-lg border border-gray-300 p-3 text-sm focus:border-indigo-500 focus:outline-none"
                          />

                          <div className="mt-3 flex flex-wrap gap-2">
                            <button
                              type="button"
                              disabled={isReviewing}
                              onClick={() =>
                                void handlePrecedentReview(
                                  precedent.id,
                                  "approved",
                                  precedentReviewNotes[precedent.id] ??
                                    precedent.lawyer_notes ??
                                    ""
                                )
                              }
                              className="rounded-lg bg-green-600 px-3 py-2 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-50"
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              disabled={isReviewing}
                              onClick={() =>
                                void handlePrecedentReview(
                                  precedent.id,
                                  "rejected",
                                  precedentReviewNotes[precedent.id] ??
                                    precedent.lawyer_notes ??
                                    ""
                                )
                              }
                              className="rounded-lg bg-red-600 px-3 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
                            >
                              Reject
                            </button>
                          </div>

                          <div className="mt-3">
                            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
                              Correct classification
                            </p>
                            <div className="flex flex-wrap gap-2">
                              {(
                                [
                                  "supporting",
                                  "adverse",
                                  "distinguishable",
                                ] as const
                              ).map((classification) => (
                                <button
                                  key={classification}
                                  type="button"
                                  disabled={isReviewing}
                                  onClick={() =>
                                    void handlePrecedentReview(
                                      precedent.id,
                                      "corrected",
                                      precedentReviewNotes[precedent.id] ??
                                        precedent.lawyer_notes ??
                                        "",
                                      classification
                                    )
                                  }
                                  className="rounded-lg border border-indigo-300 px-3 py-2 text-sm text-indigo-700 hover:bg-indigo-50 disabled:opacity-50"
                                >
                                  {classification}
                                </button>
                              ))}
                            </div>
                          </div>

                          {isReviewing && (
                            <p className="mt-3 text-xs text-gray-500">
                              Saving lawyer review...
                            </p>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-amber-200 bg-amber-50 p-5">
                    <p className="text-sm font-semibold text-amber-900">
                      AI Analysis Notice
                    </p>

                    <p className="mt-1 text-sm leading-6 text-amber-800">
                      This analysis is based only on the
                      uploaded documents. It is intended to
                      assist case preparation and does not
                      replace professional legal judgment.
                    </p>
                  </div>
                </div>
              )}
            </section>
            <section className="rounded-xl border border-blue-100 bg-white p-8 shadow">
              <div className="mb-6">
                <h2 className="text-xl font-semibold text-gray-900">
                  Legal Research & Precedent Analysis
                </h2>
                <p className="mt-2 text-sm text-gray-600">
                  Research legal issues, applicable legislation, judgments,
                  and precedents for lawyer review.
                </p>
              </div>

              <div className="mb-5 max-w-xl">
                <label
                  htmlFor="research-judge-name"
                  className="mb-2 block text-sm font-medium text-gray-700"
                >
                  Judge name (optional)
                </label>
                <input
                  id="research-judge-name"
                  type="text"
                  value={judgeName}
                  onChange={(event) => setJudgeName(event.target.value)}
                  maxLength={150}
                  placeholder="e.g. Justice name"
                  disabled={researchStarting || (!!researchRun && !["completed", "failed"].includes(researchRun.status))}
                  className="w-full rounded-lg border border-gray-300 px-4 py-3 text-sm text-gray-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100 disabled:bg-gray-100"
                />
                <p className="mt-1 text-xs text-gray-500">
                  If provided, external case-law searches will use this judge filter.
                </p>
              </div>

              <button
                type="button"
                onClick={handleStartResearch}
                disabled={
                  researchStarting ||
                  (!!researchRun &&
                    !["completed", "failed"].includes(researchRun.status))
                }
                className="rounded-lg bg-blue-700 px-6 py-3 text-sm font-medium text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:bg-gray-400"
              >
                {researchStarting
                  ? "Starting Research..."
                  : researchRun &&
                      !["completed", "failed"].includes(researchRun.status)
                    ? "Research In Progress..."
                    : "Start Legal Research"}
              </button>

              {researchError && (
                <div className="mt-5 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                  {researchError}
                </div>
              )}

              {researchRun && (
                <div className="mt-6 rounded-xl border border-gray-200 bg-gray-50 p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <h3 className="font-semibold text-gray-900">
                      Research Run #{researchRun.id}
                    </h3>
                    <span className={`rounded-full px-3 py-1 text-xs font-semibold capitalize ${getStatusClass(researchRun.status)}`}>
                      {researchRun.status}
                    </span>
                  </div>

                  <div className="mt-4 flex justify-between text-sm">
                    <span className="text-gray-600">
                      {researchRun.current_stage || "Waiting for progress"}
                    </span>
                    <span className="font-semibold">
                      {researchRun.progress}%
                    </span>
                  </div>

                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-gray-200">
                    <div
                      className="h-full rounded-full bg-blue-600 transition-all"
                      style={{ width: `${researchRun.progress}%` }}
                    />
                  </div>

                  {researchRun.research_config?.research_outcome === "completed_with_authorities" && (
                    <p className="mt-3 text-sm text-green-700">
                      Official legal provisions retrieved. These provisions are unverified and require lawyer review.
                    </p>
                  )}

                  {researchRun.research_config?.research_outcome === "completed_with_warnings" && (
                    <p className="mt-3 text-sm text-amber-700">
                      Research completed with retrieval warnings. Some sources may be missing.
                    </p>
                  )}

                  {researchRun.research_config?.research_outcome === "no_authorities_found" && (
                    <p className="mt-3 text-sm text-amber-700">
                      Research completed, but no official legal provisions were retrieved.
                    </p>
                  )}

                  {researchRun.error_message && (
                    <p className="mt-3 text-sm text-red-700">
                      {researchRun.error_message}
                    </p>
                  )}
                </div>
              )}

              {researchReport && (
                <div className="mt-8 space-y-6">
                  <h3 className="text-lg font-semibold text-gray-900">
                    Research Results
                  </h3>

                  <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                    {[
                      { label: "Legal Issues", count: researchReport.legal_issues.length },
                      { label: "Legal Authorities", count: researchReport.legal_authorities.length },
                      { label: "Judgments", count: researchReport.judgments.length },
                      { label: "Judgment Analyses", count: researchReport.judgment_analyses.length },
                    ].map((item) => (
                      <div key={item.label} className="rounded-xl border border-gray-200 bg-gray-50 p-4">
                        <p className="text-2xl font-bold text-gray-900">{item.count}</p>
                        <p className="mt-1 text-xs text-gray-600">{item.label}</p>
                      </div>
                    ))}
                  </div>

                  <div>
                    <h4 className="mb-3 font-semibold text-gray-900">
                      Identified Legal Issues
                    </h4>
                    {researchReport.legal_issues.length === 0 ? (
                      <p className="text-sm text-gray-500">No legal issues returned.</p>
                    ) : (
                      <div className="space-y-3">
                        {researchReport.legal_issues.map((issue) => (
                          <div key={issue.id} className="rounded-lg border border-gray-200 p-4">
                            <p className="font-semibold text-gray-900">{issue.title}</p>
                            {issue.issue_question && (
                              <p className="mt-2 text-sm text-gray-700">{issue.issue_question}</p>
                            )}
                            {issue.description && (
                              <p className="mt-2 text-sm text-gray-600">{issue.description}</p>
                            )}
                            <p className="mt-2 text-xs text-gray-500">
                              {issue.category || "Uncategorized"} Â· {issue.priority || "Priority not specified"}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div>
                    <h4 className="mb-3 font-semibold text-gray-900">
                      Applicable Legislation
                    </h4>
                    {researchReport.legal_authorities.length === 0 ? (
                      <p className="text-sm text-gray-500">No legal authorities returned.</p>
                    ) : (
                      <div className="space-y-3">
                        {researchReport.legal_authorities.map((authority) => (
                          <div key={authority.id} className="rounded-lg border border-gray-200 p-4">
                            <p className="font-semibold text-gray-900">{authority.law_name}</p>
                            <p className="mt-1 text-sm text-blue-800">
                              {authority.provision_type || "Provision"} {authority.provision_number || ""}
                              {authority.provision_title ? ` â€” ${authority.provision_title}` : ""}
                            </p>
                            {authority.provision_text && (
                              <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-gray-700">
                                {authority.provision_text}
                              </p>
                            )}
                            <p className="mt-2 text-xs text-gray-500">
                              Verification: {authority.verification_status || "Not verified"}
                            </p>
                            {authority.source_url && (
                              <a href={authority.source_url} target="_blank" rel="noreferrer" className="mt-2 inline-block text-sm text-blue-700 hover:underline">
                                View Source
                              </a>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div>
                    <h4 className="mb-3 font-semibold text-gray-900">
                      External Judgment References
                    </h4>
                    {researchReport.research_sources.filter(
                      (source) => source.source_type === "external_judgment"
                    ).length === 0 ? (
                      <p className="text-sm text-gray-500">
                        No external judgment references saved for this research run.
                      </p>
                    ) : (
                      <div className="space-y-3">
                        {researchReport.research_sources
                          .filter((source) => source.source_type === "external_judgment")
                          .map((source) => {
                            let metadata: {
                              citation?: string | null;
                              court?: string | null;
                              year?: string | number | null;
                              snippet?: string | null;
                            } = {};

                            try {
                              metadata = source.verification_notes
                                ? JSON.parse(source.verification_notes)
                                : {};
                            } catch {
                              metadata = {};
                            }

                            return (
                              <div
                                key={source.id}
                                className="rounded-lg border border-gray-200 p-4"
                              >
                                <p className="font-semibold text-gray-900">
                                  {source.source_name}
                                </p>
                                {(metadata.citation || metadata.court || metadata.year) && (
                                  <p className="mt-1 text-sm text-gray-600">
                                    {[metadata.citation, metadata.court, metadata.year]
                                      .filter(Boolean)
                                      .join(" ? ")}
                                  </p>
                                )}
                                {metadata.snippet && (
                                  <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-gray-700">
                                    {metadata.snippet}
                                  </p>
                                )}
                                <p className="mt-2 text-xs font-medium text-amber-700">
                                  External reference ? {source.verification_status || "Unverified"}
                                </p>
                                <p className="mt-1 text-xs text-gray-500">
                                  This is a reference/snippet, not a retrieved or verified full judgment.
                                </p>
                                <a
                                  href={source.source_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="mt-2 inline-block text-sm text-blue-700 hover:underline"
                                >
                                  Open Original Source
                                </a>
                              </div>
                            );
                          })}
                      </div>
                    )}
                  </div>

                  <div className="rounded-xl border border-amber-200 bg-amber-50 p-5">
                    <p className="text-sm font-semibold text-amber-900">
                      Legal Verification Notice
                    </p>
                    <p className="mt-1 text-sm leading-6 text-amber-800">
                      Verify all legislation, amendments, citations and
                      judgment relevance independently. AI research assists
                      case preparation and does not replace professional
                      legal judgment.
                    </p>
                  </div>
                </div>
              )}
            </section>
          </div>
        )}
      </div>
    </main>
  );
}




