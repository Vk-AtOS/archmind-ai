"use client";

import { UnverifiedMarker } from "@/components/KnowledgeCite";
import type { ChatCitation } from "@/lib/types";

/** Knowledge passages as the library gave them: source, publisher, date, licence, link, and the marker. */
export default function Citations({ items }: { items: ChatCitation[] }) {
  if (!items.length) return null;
  return (
    <ul className="mt-2 space-y-2" data-testid="chat-citations">
      {items.map((c) => (
        <li key={c.passage_id} className="rounded border border-stone-200 bg-stone-50 p-2 text-xs" data-testid="chat-citation">
          <p className="font-medium text-stone-800">{c.heading}</p>
          <p className="mt-1 whitespace-pre-line break-words text-stone-700">{c.text.length > 320 ? `${c.text.slice(0, 320)}…` : c.text}</p>
          {c.text.length > 320 && (
            <details className="mt-1">
              <summary className="cursor-pointer text-stone-500">Whole passage</summary>
              <p className="mt-1 whitespace-pre-line break-words text-stone-700">{c.text}</p>
            </details>
          )}
          <dl className="mt-2 grid grid-cols-[auto_minmax(0,1fr)] gap-x-2 gap-y-0.5 text-stone-600">
            <dt>Source</dt>
            <dd className="break-words">{c.title}</dd>
            <dt>Publisher</dt>
            <dd className="break-words">{c.publisher}</dd>
            <dt>Date</dt>
            <dd>{c.source_date === "unknown" ? "date not found" : c.source_date}</dd>
            <dt>Licence</dt>
            <dd className="break-words">{c.licence}</dd>
            <dt>Link</dt>
            <dd className="break-all">
              <a href={c.source_url} target="_blank" rel="noopener noreferrer" className="underline">
                {c.source_url}
              </a>
              {!c.source_opened && <span className="ml-1 text-amber-800">(original not opened when this was written)</span>}
            </dd>
          </dl>
          <div className="mt-2">
            <UnverifiedMarker />
          </div>
        </li>
      ))}
    </ul>
  );
}
