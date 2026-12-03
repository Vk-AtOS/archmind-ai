"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Citation, UnverifiedMarker } from "@/components/KnowledgeCite";
import Shell from "@/components/Shell";
import { api, ApiError, errorText } from "@/lib/api";
import type { KnowledgeCard } from "@/lib/types";

export default function SourcePage() {
  const { id } = useParams<{ id: string }>();
  const [card, setCard] = useState<KnowledgeCard | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<KnowledgeCard>(`/knowledge/sources/${encodeURIComponent(id)}`).then(setCard, (e) =>
      setError(e instanceof ApiError && e.status === 404 ? "This source is not in the library." : errorText(e)),
    );
  }, [id]);

  return (
    <Shell>
      <p className="mb-2 text-sm">
        <Link href="/knowledge" className="underline">
          Knowledge library
        </Link>
      </p>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      {card && (
        <article className="min-w-0 max-w-3xl">
          <h1 className="mb-2 break-words text-xl font-semibold">{card.title}</h1>
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <UnverifiedMarker />
            <span className="text-xs text-stone-500">
              {card.jurisdiction} · {card.kind}
            </span>
          </div>
          <div className="card mb-4">
            <Citation s={card} />
          </div>
          {card.passages.map((p) => (
            <section key={p.id} className="card mb-3 min-w-0">
              <h2 className="mb-1 font-medium">{p.heading}</h2>
              <p className="whitespace-pre-wrap break-words text-sm">{p.body}</p>
            </section>
          ))}
        </article>
      )}
    </Shell>
  );
}
