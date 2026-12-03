"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Citation, UnverifiedMarker } from "@/components/KnowledgeCite";
import Shell from "@/components/Shell";
import { api, errorText } from "@/lib/api";
import type { KnowledgeList, KnowledgeSearch } from "@/lib/types";

// Cited summaries of rules, standards and guidance (ARCH-197). It shows what a source says; it never
// says whether a design passes.
export default function Knowledge() {
  const [facets, setFacets] = useState<KnowledgeList | null>(null);
  const [q, setQ] = useState("");
  const [jurisdiction, setJurisdiction] = useState("");
  const [kind, setKind] = useState("");
  const [found, setFound] = useState<KnowledgeSearch | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api<KnowledgeList>("/knowledge/sources").then(setFacets, (e) => setError(errorText(e)));
  }, []);

  async function run(e: React.FormEvent) {
    e.preventDefault();
    const text = q.trim();
    if (!text) return;
    setBusy(true);
    setError("");
    const p = new URLSearchParams({ q: text, limit: "10" });
    if (jurisdiction) p.set("jurisdiction", jurisdiction);
    if (kind) p.set("kind", kind);
    try {
      setFound(await api<KnowledgeSearch>(`/knowledge/search?${p}`));
    } catch (err) {
      setFound(null);
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Shell>
      <h1 className="mb-1 text-xl font-semibold">Knowledge library</h1>
      <p className="mb-4 max-w-2xl text-sm text-stone-600">
        Short summaries of rules, standards and guidance, each with its source. They were not checked by a professional and do not say whether a design passes.
        {facets && facets.total > 0 && (
          <>
            {" "}
            <Link href="/knowledge/sources" className="underline">
              Browse all {facets.total} sources
            </Link>
            .
          </>
        )}
      </p>
      <form onSubmit={run} className="card mb-6 flex flex-wrap items-end gap-3" role="search">
        <div className="min-w-0 flex-1 basis-full sm:basis-64">
          <label className="label" htmlFor="q">
            Search
          </label>
          <input id="q" value={q} onChange={(e) => setQ(e.target.value)} maxLength={300} className="input" placeholder="e.g. setbacks for a small plot" />
        </div>
        <div className="min-w-0 flex-1 basis-32">
          <label className="label" htmlFor="jurisdiction">
            Place
          </label>
          <select id="jurisdiction" value={jurisdiction} onChange={(e) => setJurisdiction(e.target.value)} className="input">
            <option value="">All places</option>
            {Object.entries(facets?.by_jurisdiction ?? {}).map(([j, n]) => (
              <option key={j} value={j}>
                {j} ({n})
              </option>
            ))}
          </select>
        </div>
        <div className="min-w-0 flex-1 basis-32">
          <label className="label" htmlFor="kind">
            Kind
          </label>
          <select id="kind" value={kind} onChange={(e) => setKind(e.target.value)} className="input">
            <option value="">All kinds</option>
            {Object.entries(facets?.by_kind ?? {}).map(([k, n]) => (
              <option key={k} value={k}>
                {k} ({n})
              </option>
            ))}
          </select>
        </div>
        <button className="btn" disabled={busy || !q.trim()}>
          {busy ? "Searching…" : "Search"}
        </button>
      </form>
      {error && (
        <p role="alert" className="mb-4 text-sm text-red-700">
          {error}
        </p>
      )}
      {found && found.count === 0 && (
        <p data-testid="no-results" className="card max-w-2xl text-sm">
          Nothing found for “{found.query}”. The library has no passage that matches, so there is no answer to show. Try other words, or remove a filter.
        </p>
      )}
      <ul className="space-y-4" data-testid="results">
        {found?.results.map((r) => (
          <li key={r.passage_id} className="card min-w-0">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <UnverifiedMarker />
              <span className="text-xs text-stone-500">
                {r.source.jurisdiction} · {r.source.kind}
              </span>
            </div>
            <h2 className="break-words font-medium">
              <Link href={`/knowledge/${r.source.id}`} className="hover:underline">
                {r.source.title}
              </Link>
              <span className="text-stone-500"> · {r.heading}</span>
            </h2>
            <p className="my-2 whitespace-pre-wrap break-words text-sm">{r.body}</p>
            <Citation s={r.source} />
          </li>
        ))}
      </ul>
    </Shell>
  );
}
