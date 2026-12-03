"use client";

import { useEffect, useState } from "react";

import Shell from "@/components/Shell";
import { api, errorText } from "@/lib/api";
import type { Me } from "@/lib/types";

type Feedback = {
  id: string;
  user: string;
  area: string;
  would_use: string;
  estimate_close: string;
  comment: string;
  app_version: string;
  at: string;
};
type Count = { kind: string; count: number };

// Admin only (ARCH-109): feedback and usage counts of your own organisation, with CSV downloads.
export default function Pilot() {
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    api<Me>("/me").then(setMe, () => undefined);
  }, []);

  // Non-admins get one line and no further requests (ARCH-194): the API would answer 403 anyway.
  if (me && me.role !== "admin")
    return (
      <Shell>
        <h1 className="text-xl font-semibold">Not allowed</h1>
        <p className="mt-2 text-sm text-stone-600">Only an administrator can see pilot feedback.</p>
      </Shell>
    );
  return <Shell>{me ? <PilotData /> : null}</Shell>;
}

function PilotData() {
  const [feedback, setFeedback] = useState<Feedback[]>([]);
  const [counts, setCounts] = useState<Count[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Feedback[]>("/pilot/feedback").then(setFeedback, (e) => setError(errorText(e)));
    api<Count[]>("/pilot/event-counts").then(setCounts, () => undefined);
  }, []);

  return (
    <>
      <h1 className="mb-4 text-xl font-semibold">Pilot feedback and usage</h1>
      {error && (
        <p role="alert" className="mb-4 text-sm text-red-700">
          {error}
        </p>
      )}
      <section className="card mb-6 max-w-xl">
        <div className="mb-2 flex items-center justify-between">
          <h2 className="font-medium">Steps taken</h2>
          <a className="btn-secondary" href="/api/v1/pilot/event-counts.csv">
            Download CSV
          </a>
        </div>
        <table className="w-full text-sm">
          <tbody>
            {counts.map((c) => (
              <tr key={c.kind} className="border-t border-stone-200">
                <td className="py-1">{c.kind.replaceAll("_", " ")}</td>
                <td className="py-1 text-right tabular-nums">{c.count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="card">
        <div className="mb-2 flex items-center justify-between">
          <h2 className="font-medium">Feedback ({feedback.length})</h2>
          <a className="btn-secondary" href="/api/v1/pilot/feedback.csv" title="Times in the CSV are UTC">
            Download CSV (times in UTC)
          </a>
        </div>
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="text-stone-500">
              <th>When (your local time)</th>
              <th>Who</th>
              <th>About</th>
              <th>Would use</th>
              <th>Estimate close</th>
              <th>Comment</th>
            </tr>
          </thead>
          <tbody>
            {feedback.map((f) => (
              <tr key={f.id} className="border-t border-stone-200 align-top">
                <td className="py-1 pr-2">{new Date(f.at).toLocaleString()}</td>
                <td className="pr-2">{f.user}</td>
                <td className="pr-2">{f.area.replace("_", " ")}</td>
                <td className="pr-2">{f.would_use.replaceAll("_", " ")}</td>
                <td className="pr-2">{f.estimate_close.replaceAll("_", " ")}</td>
                <td className="whitespace-pre-wrap">{f.comment}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
