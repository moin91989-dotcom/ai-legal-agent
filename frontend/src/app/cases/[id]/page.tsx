
"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";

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

  const [deletingDocumentId, setDeletingDocumentId] =
    useState<number | null>(null);

  const loadDocuments = async () => {
    const token = localStorage.getItem("access_token");

    if (!token) {
      setDocumentsError("You are not logged in.");
      setDocumentsLoading(false);
      return;
    }

    try {
      setDocumentsLoading(true);
      setDocumentsError("");

      const response = await fetch(
        `http://127.0.0.1:8000/cases/${caseId}/documents`,
        {
          method: "GET",
          headers: {
            Authorization: `Bearer ${token}`,
          },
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
    const token = localStorage.getItem("access_token");

    if (!token) {
      setError("You are not logged in.");
      setLoading(false);
      return;
    }

    fetch(`http://127.0.0.1:8000/cases/${caseId}`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${token}`,
      },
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

    const token = localStorage.getItem("access_token");

    if (!token) {
      setUploadError("You are not logged in.");
      return;
    }

    setUploading(true);
    setUploadMessage("");
    setUploadError("");

    try {
      const formData = new FormData();
      formData.append("file", selectedFile);

      const response = await fetch(
        `http://127.0.0.1:8000/cases/${caseId}/documents`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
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
    const token = localStorage.getItem("access_token");

    if (!token) {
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
      const response = await fetch(
        `http://127.0.0.1:8000/cases/${caseId}/documents/${documentId}`,
        {
          method: "DELETE",
          headers: {
            Authorization: `Bearer ${token}`,
          },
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
    const token = localStorage.getItem("access_token");

    if (!token) {
      setAnalysisError("You are not logged in.");
      return;
    }

    setAnalyzing(true);
    setAnalysisError("");
    setAnalysisResult(null);

    try {
      const response = await fetch(
        `http://127.0.0.1:8000/cases/${caseId}/analyze`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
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
              📄 {sourceDocument}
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
              “{sourceSnippet}”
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
            ← Back to Dashboard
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
                                📄 {document.filename}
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
                      Phase 1 — Case Understanding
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
                        {analysisResult.events.length} events
                      </span>
                    </div>

                    {analysisResult.events.length === 0 ? (
                      <p className="text-sm text-gray-500">
                        No events identified.
                      </p>
                    ) : (
                      <div className="relative space-y-4 border-l-2 border-blue-200 pl-6">
                        {analysisResult.events.map(
                          (event, index) => (
                            <div
                              key={index}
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
          </div>
        )}
      </div>
    </main>
  );
}