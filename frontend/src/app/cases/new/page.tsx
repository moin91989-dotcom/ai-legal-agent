
"use client";

import { useState } from "react";

export default function NewCasePage() {
  const [caseName, setCaseName] = useState("");
  const [caseNumber, setCaseNumber] = useState("");
  const [caseType, setCaseType] = useState("");
  const [description, setDescription] = useState("");

  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");

  const handleCreateCase = async (event: React.FormEvent) => {
    event.preventDefault();

    const token = localStorage.getItem("access_token");

    if (!token) {
      setMessage("You are not logged in.");
      return;
    }

    setLoading(true);
    setMessage("");

    try {
      const params = new URLSearchParams();

      params.append("case_name", caseName);

      if (caseNumber.trim()) {
        params.append("case_number", caseNumber);
      }

      if (caseType.trim()) {
        params.append("case_type", caseType);
      }

      if (description.trim()) {
        params.append("description", description);
      }

      const response = await fetch(
        `http://127.0.0.1:8000/cases/?${params.toString()}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        const errorMessage =
          typeof data.detail === "string"
            ? data.detail
            : "Failed to create case.";

        throw new Error(errorMessage);
      }

      setMessage("Case created successfully.");

      setCaseName("");
      setCaseNumber("");
      setCaseType("");
      setDescription("");
    } catch (error) {
      if (error instanceof Error) {
        setMessage(error.message);
      } else {
        setMessage("Something went wrong.");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="min-h-screen bg-gray-100 p-8">
      <div className="mx-auto max-w-3xl">
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-gray-900">
            Create New Case
          </h1>

          <p className="mt-2 text-gray-600">
            Enter the basic information about the legal case.
          </p>
        </div>

        <div className="rounded-xl bg-white p-8 shadow">
          <form onSubmit={handleCreateCase} className="space-y-6">
            <div>
              <label className="mb-2 block font-medium text-gray-900">
                Case Name *
              </label>

              <input
                type="text"
                value={caseName}
                onChange={(event) => setCaseName(event.target.value)}
                placeholder="e.g. Property Dispute"
                className="w-full rounded-lg border border-gray-300 p-3 outline-none focus:border-blue-500"
                required
              />
            </div>

            <div>
              <label className="mb-2 block font-medium text-gray-900">
                Case Number
              </label>

              <input
                type="text"
                value={caseNumber}
                onChange={(event) => setCaseNumber(event.target.value)}
                placeholder="e.g. CIV-2026-001"
                className="w-full rounded-lg border border-gray-300 p-3 outline-none focus:border-blue-500"
              />
            </div>

            <div>
              <label className="mb-2 block font-medium text-gray-900">
                Case Type
              </label>

              <input
                type="text"
                value={caseType}
                onChange={(event) => setCaseType(event.target.value)}
                placeholder="e.g. Civil, Criminal, Family"
                className="w-full rounded-lg border border-gray-300 p-3 outline-none focus:border-blue-500"
              />
            </div>

            <div>
              <label className="mb-2 block font-medium text-gray-900">
                Description
              </label>

              <textarea
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="Brief description of the case..."
                rows={6}
                className="w-full resize-none rounded-lg border border-gray-300 p-3 outline-none focus:border-blue-500"
              />
            </div>

            {message && (
              <div
                className={`rounded-lg p-4 ${
                  message === "Case created successfully."
                    ? "bg-green-50 text-green-700"
                    : "bg-red-50 text-red-700"
                }`}
              >
                {message}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-lg bg-blue-600 p-3 font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-blue-300"
            >
              {loading ? "Creating Case..." : "Create Case"}
            </button>
          </form>
        </div>
      </div>
    </main>
  );
}
