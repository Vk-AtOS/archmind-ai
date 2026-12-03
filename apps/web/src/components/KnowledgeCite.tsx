import type { KnowledgeSource } from "@/lib/types";

/** The marker every knowledge passage carries: nothing in the library has been checked by a professional. */
export function UnverifiedMarker() {
  return (
    <span data-testid="unverified" className="inline-block rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs text-amber-800">
      Summary, not checked by a professional
    </span>
  );
}

/** Who said it, when, under what licence, and where to read the original. */
export function Citation({ s }: { s: KnowledgeSource }) {
  return (
    <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-xs text-stone-600">
      <dt>Publisher</dt>
      <dd className="break-words">{s.publisher}</dd>
      <dt>Document</dt>
      <dd className="break-words">{s.source_title}</dd>
      <dt>Date</dt>
      <dd>{s.source_date === "unknown" ? "date not found" : s.source_date}</dd>
      <dt>Licence</dt>
      <dd className="break-words">{s.licence}</dd>
      <dt>Source</dt>
      <dd className="break-all">
        <a href={s.source_url} target="_blank" rel="noopener noreferrer" className="underline">
          {s.source_url}
        </a>
        {!s.source_opened && <span className="ml-1 text-amber-800">(original not opened when this was written)</span>}
      </dd>
    </dl>
  );
}
