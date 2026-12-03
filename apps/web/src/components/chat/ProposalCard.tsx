"use client";

import { money, type ChatChecks, type ChatProposal, type TemperatureDifference } from "@/lib/types";

function Checks({ c }: { c: ChatChecks }) {
  return (
    <div data-testid="proposal-checks">
      <p>
        Checks: {c.newly_failing.length} newly failing, {c.newly_resolved.length} no longer failing, {c.unchanged_count} unchanged.
      </p>
      {c.newly_failing.map((x, i) => (
        <p key={i} className="font-medium text-red-700" data-testid="newly-failing">
          Newly failing: {x.rule_id} ({x.subject})
        </p>
      ))}
      {c.newly_resolved.map((x, i) => (
        <p key={i} className="text-stone-600">
          No longer failing: {x.rule_id} ({x.subject})
        </p>
      ))}
      <p className="text-stone-600">{c.summary_after}</p>
    </div>
  );
}

function Temperature({ t }: { t: TemperatureDifference }) {
  return (
    <div data-testid="proposal-temperature">
      <p>
        Indicative annual mean indoor temperature:{" "}
        <span className="font-medium" data-testid="temperature-display">
          {t.display}
        </span>{" "}
        ({t.direction}).
      </p>
      <p className="text-xs text-amber-800">{t.caveat}</p>
      {t.orientation_assumed && <p className="text-xs text-stone-600">{t.orientation_note}</p>}
      {t.unverified_figures > 0 && <p className="text-xs text-stone-600">{t.unverified_figures} of the model&apos;s figures are not verified.</p>}
    </div>
  );
}

/** What an edit WOULD do. Nothing is saved until Apply; Apply goes through the edits route (ChatPanel). */
export default function ProposalCard({
  p,
  canEdit,
  busy,
  onApply,
  onDiscard,
  error,
}: {
  p: ChatProposal;
  canEdit: boolean;
  busy: boolean;
  onApply: () => void;
  onDiscard: () => void;
  error: string;
}) {
  if (!p.ok || !p.checks || !p.cost) {
    return (
      <div className="mt-2 rounded border border-red-200 bg-red-50 p-2 text-xs text-red-800" data-testid="proposal-refused">
        <p className="font-medium">{p.summary}</p>
        <p>Not possible: {p.refused?.message}</p>
      </div>
    );
  }
  return (
    <div className="mt-2 space-y-2 rounded border border-stone-300 bg-white p-3 text-xs text-stone-800" data-testid="proposal-card">
      <p className="text-sm font-medium">{p.summary}</p>
      {p.notes.map((n, i) => (
        <p key={i} className="text-stone-600">
          {n}
        </p>
      ))}
      {p.rooms.length > 0 && (
        <ul className="list-disc space-y-0.5 pl-4" data-testid="proposal-rooms">
          {p.rooms.map((r) => (
            <li key={r.room_id} className="break-words">
              {r.name} (floor {r.floor}): {r.before || "new"} → {r.after || "removed"}
            </li>
          ))}
        </ul>
      )}
      <Checks c={p.checks} />
      <p data-testid="proposal-cost">
        Indicative cost: {money(p.cost.total_before, p.cost.currency)} → {money(p.cost.total_after, p.cost.currency)} ({p.cost.delta >= 0 ? "+" : "−"}
        {money(Math.abs(p.cost.delta), p.cost.currency)}).
      </p>
      {p.temperature && <Temperature t={p.temperature} />}
      {p.alternatives.length > 1 && (
        <p className="text-stone-600">
          Applying makes {p.alternatives.length} new options ({p.alternatives.map((a) => a.label).join(", ")}) from the changed brief; the first is described above.
        </p>
      )}
      {error && (
        <p role="alert" className="text-red-700" data-testid="apply-error">
          {error}
        </p>
      )}
      {canEdit ? (
        <div className="flex gap-2">
          <button className="btn" disabled={busy} onClick={onApply} data-testid="chat-apply">
            Apply
          </button>
          <button className="btn-secondary" disabled={busy} onClick={onDiscard} data-testid="chat-discard">
            Discard
          </button>
        </div>
      ) : (
        <p className="text-stone-600" data-testid="no-apply">
          Your role can see what this would do but cannot apply edits.
        </p>
      )}
      <p className="text-stone-500">Nothing is saved until you press Apply.</p>
    </div>
  );
}
