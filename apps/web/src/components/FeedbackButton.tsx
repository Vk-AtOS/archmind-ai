"use client";

import { useState } from "react";

import { api, errorText } from "@/lib/api";

/** Pilot feedback (ARCH-109): a button that opens a short form. Optional; it never blocks the workflow. */
export default function FeedbackButton({ projectId, optionId }: { projectId: string; optionId?: string }) {
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  async function send(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setError("");
    try {
      await api("/pilot/feedback", {
        method: "POST",
        body: {
          project_id: projectId,
          option_id: optionId ?? null,
          area: f.get("area"),
          would_use: f.get("would_use"),
          estimate_close: f.get("estimate_close"),
          comment: f.get("comment"),
        },
      });
      setSent(true);
      setOpen(false);
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <div className="relative">
      <button className="btn-secondary" onClick={() => setOpen(!open)} data-testid="feedback-open">
        {sent ? "Thanks for the feedback" : "Give feedback"}
      </button>
      {open && (
        <form onSubmit={send} className="card absolute right-0 z-10 mt-2 w-96 max-w-[calc(100vw-2rem)] space-y-3 shadow-lg" data-testid="feedback-form">
          <div>
            <label className="label" htmlFor="fb-area">
              About
            </label>
            <select id="fb-area" name="area" className="input" defaultValue="other">
              <option value="layout">The layout</option>
              <option value="checks">The rule checks</option>
              <option value="estimate">The estimate</option>
              <option value="3d_view">The 3D view</option>
              <option value="other">Something else</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="fb-use">
              Would you use this on your next project?
            </label>
            <select id="fb-use" name="would_use" className="input" required defaultValue="">
              <option value="" disabled>
                Choose…
              </option>
              <option value="yes">Yes</option>
              <option value="no">No</option>
              <option value="not_sure">Not sure</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="fb-est">
              Is this estimate close to your own?
            </label>
            <select id="fb-est" name="estimate_close" className="input" required defaultValue="">
              <option value="" disabled>
                Choose…
              </option>
              <option value="yes">Yes</option>
              <option value="no">No</option>
              <option value="did_not_compare">Did not compare</option>
            </select>
          </div>
          <div>
            <label className="label" htmlFor="fb-comment">
              Comment (optional)
            </label>
            <textarea id="fb-comment" name="comment" maxLength={2000} rows={3} className="input" />
          </div>
          {error && (
            <p role="alert" className="text-sm text-red-700">
              {error}
            </p>
          )}
          <div className="flex gap-2">
            <button className="btn">Send</button>
            <button type="button" className="btn-secondary" onClick={() => setOpen(false)}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
