"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { UnverifiedMarker } from "@/components/KnowledgeCite";
import Shell from "@/components/Shell";
import { api, errorText } from "@/lib/api";
import type { KnowledgeList } from "@/lib/types";

export default function Sources() {
  const [list, setList] = useState<KnowledgeList | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<KnowledgeList>("/knowledge/sources").then(setList, (e) => setError(errorText(e)));
  }, []);

  return (
    <Shell>
      <p className="mb-2 text-sm">
        <Link href="/knowledge" className="underline">
          Knowledge library
        </Link>
      </p>
      <h1 className="mb-1 text-xl font-semibold">All sources</h1>
      <p className="mb-4">
        <UnverifiedMarker />
      </p>
      {error && (
        <p role="alert" className="mb-4 text-sm text-red-700">
          {error}
        </p>
      )}
      {list && list.total === 0 && <p className="card max-w-2xl text-sm">The library has no sources yet.</p>}
      <ul className="space-y-3">
        {list?.items.map((s) => (
          <li key={s.id} className="card min-w-0">
            <Link href={`/knowledge/${s.id}`} className="break-words font-medium hover:underline">
              {s.title}
            </Link>
            <p className="break-words text-xs text-stone-600">
              {s.jurisdiction} · {s.kind} · {s.publisher} · {s.source_date === "unknown" ? "date not found" : s.source_date} · {s.passage_count} passages
            </p>
          </li>
        ))}
      </ul>
    </Shell>
  );
}
