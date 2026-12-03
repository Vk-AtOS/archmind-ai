"use client";

// Revision line and a manual "Move a wall" form (ARCH-200). The form calls the edit engine's preview,
// shows the difference, and applies on confirm. The chat sidebar will use the same two endpoints.
import { useEffect, useState } from "react";

import { api, ApiError, errorText } from "@/lib/api";
import { useCan } from "@/lib/roles";
import { money, type OptionDetail } from "@/lib/types";
import { fromUnit, lenU, useUnit } from "@/lib/units";

type Revision = {
  id: string;
  label: string;
  revision: number;
  root_label: string;
  parent_option_id: string | null;
  edit: Record<string, unknown> | null;
};
type Revisions = { option: Revision; chain: Revision[]; children: Revision[] };
type Size = { clear_width_m: number; clear_depth_m: number; clear_area_m2: number };
type CheckChange = { rule_id: string; subject: string };
type Preview = {
  notes: string[];
  diff: {
    rooms: { room_id: string; name: string; floor: number; before: Size | null; after: Size | null }[];
    checks: {
      newly_failing: CheckChange[];
      newly_resolved: CheckChange[];
      unchanged_count: number;
      summary_before: { text: string };
      summary_after: { text: string };
    };
    estimate: { currency: string; total_before: number; total_after: number; total_delta: number };
  };
};

const SIDES = ["front", "rear", "left", "right"] as const;
const name = (r: Revision) => r.label.replace("option-", "option ");

function refusal(e: unknown): string {
  if (e instanceof ApiError && e.detail && typeof e.detail === "object" && "message" in e.detail) {
    return String((e.detail as { message: unknown }).message);
  }
  return errorText(e);
}

export default function RevisionPanel({ opt }: { opt: OptionDetail }) {
  const unit = useUnit();
  const canEdit = useCan("create_brief");
  const [rev, setRev] = useState<Revisions | null>(null);
  const rooms = opt.layout.floors.flatMap((f) => f.rooms);
  const [room, setRoom] = useState(rooms[0]?.id ?? "");
  const [side, setSide] = useState<(typeof SIDES)[number]>("front");
  const [dist, setDist] = useState("");
  const [pv, setPv] = useState<Preview | null>(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Revisions>(`/options/${opt.id}/revisions`).then(setRev, () => setRev(null));
  }, [opt.id]);

  // Millimetres to 0.1 mm, positive = away from the room (the room grows).
  const mm = Math.round(fromUnit(Number(dist), unit) * 10000) / 10;
  const op = { op: "move_wall", room_id: room, side, distance_mm: mm };
  const valid = dist.trim() !== "" && Number.isFinite(mm) && mm !== 0;

  async function preview() {
    setBusy(true);
    setMsg("");
    setPv(null);
    try {
      setPv(await api<Preview>(`/options/${opt.id}/edits/preview`, { method: "POST", body: op }));
    } catch (e) {
      setMsg(refusal(e));
    } finally {
      setBusy(false);
    }
  }

  async function apply() {
    setBusy(true);
    setMsg("");
    try {
      const r = await api<{ options: { id: string }[] }>(`/options/${opt.id}/edits`, { method: "POST", body: op });
      window.location.href = `/options/${r.options[0].id}`;
    } catch (e) {
      setMsg(refusal(e));
      setBusy(false);
    }
  }

  const parent = rev?.chain.length ? rev.chain[rev.chain.length - 2] : undefined;
  return (
    <section className="card mb-6" data-testid="revision-panel">
      {rev && (
        <p className="text-sm text-stone-700" data-testid="revision-line">
          Revision {rev.option.revision} of {rev.option.root_label.replace("option-", "option ")}
          {parent && (
            <>
              , edited from <a className="underline" href={`/options/${parent.id}`}>{name(parent)}</a>
            </>
          )}
          .{" "}
          {rev.children.length > 0 && (
            <>
              Edited versions:{" "}
              {rev.children.map((c, i) => (
                <span key={c.id}>
                  {i > 0 && ", "}
                  <a className="underline" href={`/options/${c.id}`}>{name(c)}</a>
                </span>
              ))}
              .
            </>
          )}
        </p>
      )}
      {canEdit && (
        <details className="mt-2" data-testid="move-wall">
          <summary className="cursor-pointer text-sm font-medium">Move a wall</summary>
          <p className="mt-1 text-xs text-stone-500">
            Positive distances make the room bigger on that side, negative smaller. This saves a new revision; the
            option you are looking at is not changed.
          </p>
          <div className="mt-2 flex flex-wrap items-end gap-3 text-sm">
            <label className="flex flex-col">
              Room
              <select value={room} onChange={(e) => setRoom(e.target.value)} className="rounded border border-stone-300 bg-white px-1 py-1">
                {opt.layout.floors.flatMap((f) =>
                  f.rooms.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name} (floor {f.level})
                    </option>
                  )),
                )}
              </select>
            </label>
            <label className="flex flex-col">
              Side
              <select value={side} onChange={(e) => setSide(e.target.value as (typeof SIDES)[number])} className="rounded border border-stone-300 bg-white px-1 py-1">
                {SIDES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col">
              Distance ({unit})
              <input
                value={dist}
                onChange={(e) => setDist(e.target.value)}
                inputMode="decimal"
                aria-label={`Distance in ${unit}`}
                className="w-28 rounded border border-stone-300 px-2 py-1"
              />
            </label>
            <button className="btn-secondary" disabled={!valid || busy} onClick={preview}>
              Preview
            </button>
          </div>
          {msg && (
            <p role="alert" className="mt-2 text-sm text-red-700" data-testid="edit-refused">
              {msg}
            </p>
          )}
          {pv && (
            <div className="mt-3 text-sm" data-testid="edit-preview">
              <ul className="list-disc pl-5">
                {pv.diff.rooms.map((r) => (
                  <li key={r.room_id}>
                    {r.name} (floor {r.floor}): {r.before ? `${lenU(r.before.clear_width_m, unit)} × ${lenU(r.before.clear_depth_m, unit)}` : "new"} →{" "}
                    {r.after ? `${lenU(r.after.clear_width_m, unit)} × ${lenU(r.after.clear_depth_m, unit)}` : "removed"}
                  </li>
                ))}
              </ul>
              <p className="mt-2">
                Checks: {pv.diff.checks.newly_failing.length} newly failing, {pv.diff.checks.newly_resolved.length} no longer failing,{" "}
                {pv.diff.checks.unchanged_count} unchanged. {pv.diff.checks.summary_after.text}
              </p>
              {[...pv.diff.checks.newly_failing].map((c, i) => (
                <p key={i} className="text-red-700">
                  Now failing: {c.rule_id} ({c.subject})
                </p>
              ))}
              <p className="mt-1">
                Estimate: {money(pv.diff.estimate.total_before, pv.diff.estimate.currency)} → {money(pv.diff.estimate.total_after, pv.diff.estimate.currency)} (
                {pv.diff.estimate.total_delta >= 0 ? "+" : "−"}
                {money(Math.abs(pv.diff.estimate.total_delta), pv.diff.estimate.currency)}). Indicative only.
              </p>
              <button className="btn mt-3" disabled={busy} onClick={apply} data-testid="apply-edit">
                Apply as a new revision
              </button>
            </div>
          )}
        </details>
      )}
    </section>
  );
}
