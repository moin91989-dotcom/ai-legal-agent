
"use client";

import { useEffect, useState } from "react";

type User = {
  user_id: number;
  name: string;
  email: string;
};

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

export default function Dashboard() {
  const [user, setUser] = useState<User | null>(null);
  const [cases, setCases] = useState<Case[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const token = localStorage.getItem("access_token");

    if (!token) {
      setError("You are not logged in.");
      setLoading(false);
      return;
    }

    const headers = {
      Authorization: `Bearer ${token}`,
    };

    Promise.all([
      fetch("http://127.0.0.1:8000/auth/me", {
        method: "GET",
        headers,
      }),
      fetch("http://127.0.0.1:8000/cases/", {
        method: "GET",
        headers,
      }),
    ])
      .then(async ([userResponse, casesResponse]) => {
        const userData = await userResponse.json();
        const casesData = await casesResponse.json();

        if (!userResponse.ok) {
          throw new Error(
            userData.detail || "Failed to load lawyer profile."
          );
        }

        if (!casesResponse.ok) {
          throw new Error(
            casesData.detail || "Failed to load cases."
          );
        }

        setUser(userData);
        setCases(casesData);
      })
      .catch((err) => {
        setError(err.message || "Something went wrong.");
      })
      .finally(() => {
        setLoading(false);
      });
  }, []);

  return (
    <main className="min-h-screen bg-gray-100 p-8">
      <div className="mx-auto max-w-6xl">
        {/* Header */}
        <div className="mb-8 flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-gray-900">
              AI Legal Agent Dashboard
            </h1>

            <p className="mt-2 text-gray-600">
              Your legal case preparation workspace.
            </p>
          </div>

          <button
            type="button"
            onClick={() => {
              window.location.href = "/cases/new";
            }}
            className="rounded-lg bg-blue-600 px-5 py-3 font-medium text-white shadow hover:bg-blue-700"
          >
            + Create New Case
          </button>
        </div>

        {/* Loading */}
        {loading && (
          <div className="rounded-xl bg-white p-6 shadow">
            <p className="text-gray-600">Loading dashboard...</p>
          </div>
        )}

        {/* Error */}
        {!loading && error && (
          <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-red-700">
            {error}
          </div>
        )}

        {/* Dashboard Content */}
        {!loading && !error && (
          <>
            {/* Lawyer Profile */}
            {user && (
              <section className="mb-8 rounded-xl bg-white p-6 shadow">
                <h2 className="mb-4 text-xl font-semibold text-gray-900">
                  Lawyer Profile
                </h2>

                <div className="grid gap-4 md:grid-cols-3">
                  <div>
                    <p className="text-sm text-gray-500">Name</p>
                    <p className="font-medium text-gray-900">
                      {user.name}
                    </p>
                  </div>

                  <div>
                    <p className="text-sm text-gray-500">Email</p>
                    <p className="font-medium text-gray-900">
                      {user.email}
                    </p>
                  </div>

                  <div>
                    <p className="text-sm text-gray-500">User ID</p>
                    <p className="font-medium text-gray-900">
                      {user.user_id}
                    </p>
                  </div>
                </div>
              </section>
            )}

            {/* Cases */}
            <section>
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-2xl font-semibold text-gray-900">
                    My Cases
                  </h2>

                  <p className="mt-1 text-gray-600">
                    Cases belonging to your account.
                  </p>
                </div>

                <span className="rounded-full bg-gray-200 px-3 py-1 text-sm font-medium text-gray-700">
                  {cases.length} {cases.length === 1 ? "Case" : "Cases"}
                </span>
              </div>

              {cases.length === 0 ? (
                <div className="rounded-xl bg-white p-8 text-center shadow">
                  <h3 className="text-lg font-semibold text-gray-900">
                    No cases yet
                  </h3>

                  <p className="mt-2 text-gray-600">
                    Create your first case to begin the legal research
                    workflow.
                  </p>
                </div>
              ) : (
                <div className="grid gap-5 md:grid-cols-2">
                  {cases.map((caseItem) => (
                    <div
                      key={caseItem.case_id}
                      className="rounded-xl bg-white p-6 shadow transition hover:shadow-md"
                    >
                      <div className="mb-4 flex items-start justify-between gap-4">
                        <div>
                          <h3 className="text-lg font-semibold text-gray-900">
                            {caseItem.case_name}
                          </h3>

                          <p className="mt-1 text-sm text-gray-500">
                            Case #{caseItem.case_id}
                          </p>
                        </div>

                        <span className="rounded-full bg-green-100 px-3 py-1 text-xs font-medium capitalize text-green-700">
                          {caseItem.status}
                        </span>
                      </div>

                      <div className="space-y-2 text-sm">
                        <p>
                          <span className="font-medium text-gray-700">
                            Case Number:
                          </span>{" "}
                          <span className="text-gray-600">
                            {caseItem.case_number || "Not provided"}
                          </span>
                        </p>

                        <p>
                          <span className="font-medium text-gray-700">
                            Case Type:
                          </span>{" "}
                          <span className="text-gray-600">
                            {caseItem.case_type || "Not provided"}
                          </span>
                        </p>
                      </div>

                      <button
                         type="button"
                         onClick={() => {
                            window.location.href = `/cases/${caseItem.case_id}`;
                        }}
                        className="mt-5 w-full rounded-lg border border-gray-300 px-4 py-2 font-medium text-gray-700 hover:bg-gray-50"
                      >
                        Open Case
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </main>
  );
}
