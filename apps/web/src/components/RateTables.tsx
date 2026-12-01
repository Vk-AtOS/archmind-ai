"use client";

import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";
import type { Project, RateTable } from "@/lib/types";

/** Which prices a project's estimates use (ARCH-153). */
export function RatePicker({ project, onChange }: { project: Project; onChange: (p: Project) => void }) {
  const [tables, setTables] = useState<RateTable[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    api<RateTable[]>("/rate-tables").then(setTables, (e) => setError(errorText(e)));
  }, []);

  async function choose(rate_table: string) {
    setError("");
    try {
      onChange(await api<Project>(`/projects/${project.id}/rate-table`, { method: "PUT", body: { rate_table } }));
    } catch (e) {
      setError(errorText(e));
    }
  }

  return (
    <div className="mb-6 max-w-md">
      <label className="label" htmlFor="rate_table">
        Cost rates
      </label>
      <select id="rate_table" className="input" value={project.rate_table} onChange={(e) => choose(e.target.value)}>
        {tables.map((t) => (
          <option key={t.id} value={t.id}>
            {t.label} · {t.status}
          </option>
        ))}
      </select>
      <p className="mt-1 text-xs text-stone-500">Changing this updates every estimate in the project. Recorded actual costs keep theirs.</p>
      {error && (
        <p role="alert" className="mt-1 text-sm text-red-700">
          {error}
        </p>
      )}
    </div>
  );
}

const TEXT_FIELDS = [
  ["rate-name", "name", "Name", "Partner rates", 80],
  ["rate-city", "city", "City", "Bengaluru", 100],
  ["rate-source", "source", "Source", "Who supplied these prices", 300],
] as const;

/** Upload an organisation's own prices. Tables cannot be edited: new prices are a new table. */
export function RateUpload() {
  const [tables, setTables] = useState<RateTable[]>([]);
  const [error, setError] = useState("");
  const load = () => api<RateTable[]>("/rate-tables").then(setTables, (e) => setError(errorText(e)));
  useEffect(() => {
    load();
  }, []);

  async function upload(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const el = e.currentTarget;
    const f = new FormData(el);
    setError("");
    try {
      const csv = await (f.get("file") as File).text();
      const text = Object.fromEntries(TEXT_FIELDS.map(([, key]) => [key, f.get(key)]));
      await api("/rate-tables", { method: "POST", body: { ...text, effective_from: f.get("effective_from"), csv } });
      el.reset();
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <section className="card mt-6 max-w-2xl">
      <h2 className="font-medium">Cost rates</h2>
      <p className="mt-1 text-sm text-stone-600">
        Upload your own prices, then choose them on a project. Only your organisation can use them, and only admins can
        upload. A table cannot be edited: upload new prices as a new table. Fill in the rate column of the{" "}
        <a className="underline" href="/api/v1/rate-tables/template.csv" data-testid="rate-template">
          CSV template
        </a>{" "}
        in INR. Every row needs a price.
      </p>
      <ul className="mt-3 text-sm" data-testid="rate-tables">
        {tables.map((t) => (
          <li key={t.id} className="border-b border-stone-100 py-1">
            {t.label} · {t.status} · {t.source}
          </li>
        ))}
      </ul>
      <form onSubmit={upload} className="mt-4 grid gap-3 sm:grid-cols-2">
        {TEXT_FIELDS.map(([id, key, label, hint, max]) => (
          <div key={id}>
            <label className="label" htmlFor={id}>
              {label}
            </label>
            <input id={id} name={key} required maxLength={max} placeholder={hint} className="input" />
          </div>
        ))}
        <div>
          <label className="label" htmlFor="rate-from">
            Prices from
          </label>
          <input id="rate-from" name="effective_from" type="date" required className="input" />
        </div>
        <div>
          <label className="label" htmlFor="rate-file">
            CSV file
          </label>
          <input id="rate-file" name="file" type="file" accept=".csv,text/csv" required className="input" />
        </div>
        <button className="btn self-end">Upload rates</button>
      </form>
      {error && (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {error}
        </p>
      )}
    </section>
  );
}
