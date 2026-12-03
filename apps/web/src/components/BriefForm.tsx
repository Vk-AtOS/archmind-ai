"use client";

import { useEffect, useRef, useState } from "react";

import { api, errorText } from "@/lib/api";
import type { BriefOut, DefaultSetbacks } from "@/lib/types";
import { fromUnit, toUnit, type Unit, useUnit } from "@/lib/units";

const SIDES = ["front", "rear", "left", "right"] as const;
type Side = (typeof SIDES)[number];
const LABEL: Record<Side, string> = { front: "Front setback", rear: "Rear setback", left: "Left setback", right: "Right setback" };

const num = (f: FormData, k: string) => Number(f.get(k));
const round3 = (v: number) => Math.round(v * 1000) / 1000;

// Defaults round UP so that a 3 m minimum shows as 9.85 ft (3.0023 m), not 9.84 ft (2.9992 m), which would fail it.
const shown = (m: number, unit: Unit) => {
  const dp = unit === "cm" || unit === "mm" ? 1 : 100;
  return String(Math.ceil(toUnit(m, unit) * dp - 1e-9) / dp);
};

/**
 * New brief (ARCH-196). The setback fields start from what the project's rule pack asks for on the entered
 * plot, not from fixed numbers. A side the user has not typed in is left out of the request, so the server
 * fills it with the pack's exact figure; a side the user typed in is sent as typed.
 */
export default function BriefForm({ projectId, onCreated }: { projectId: string; onCreated: (b: BriefOut) => void }) {
  const unit = useUnit();
  const formRef = useRef<HTMLFormElement>(null);
  const [plotKey, setPlotKey] = useState("");
  const [defaults, setDefaults] = useState<DefaultSetbacks | null>(null);
  const [typed, setTyped] = useState<Partial<Record<Side, { raw: string; unit: Unit }>>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const metres = (f: FormData, k: string) => round3(fromUnit(num(f, k), unit));
  const readPlot = () => {
    const f = new FormData(formRef.current!);
    const w = metres(f, "plot_width_m");
    const d = metres(f, "plot_depth_m");
    return w > 0 && d > 0 ? `${w}x${d}` : "";
  };

  // Re-read the plot after every render that changed the unit (the plot fields restart from their defaults then).
  useEffect(() => {
    setPlotKey(readPlot());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [unit]);

  useEffect(() => {
    setDefaults(null);
    if (!plotKey) return;
    const [w, d] = plotKey.split("x");
    let live = true;
    const t = setTimeout(() => {
      api<DefaultSetbacks>(`/projects/${projectId}/default-setbacks?plot_width_m=${w}&plot_depth_m=${d}`).then(
        (s) => live && setDefaults(s),
        () => undefined, // no figures for this plot: the fields stay empty and the server says so on submit
      );
    }, 250);
    return () => {
      live = false;
      clearTimeout(t);
    };
  }, [plotKey, projectId]);

  const value = (s: Side) => {
    const t = typed[s];
    if (t) return t.unit === unit ? t.raw : t.raw === "" ? "" : shown(fromUnit(Number(t.raw), t.unit), unit);
    return defaults ? shown(defaults[s], unit) : "";
  };

  async function generate(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const rooms = [
      { type: "living" },
      { type: "kitchen" },
      { type: "bedroom", count: num(f, "bedrooms") },
      { type: "bathroom", count: num(f, "bathrooms") },
      ...(f.get("dining") ? [{ type: "dining" }] : []),
    ];
    const setbacks = Object.fromEntries(SIDES.filter((s) => typed[s] && value(s) !== "").map((s) => [s, metres(f, s)]));
    const brief = {
      plot_width_m: metres(f, "plot_width_m"),
      plot_depth_m: metres(f, "plot_depth_m"),
      ...(Object.keys(setbacks).length ? { setbacks } : {}),
      floors: num(f, "floors"),
      rooms,
    };
    setBusy(true);
    setError("");
    try {
      onCreated(await api<BriefOut>(`/projects/${projectId}/briefs`, { method: "POST", body: brief }));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const field = (name: string, label: string, v: number, step = 0.1, min = 0, onInput?: () => void) => (
    <div>
      <label className="label" htmlFor={name}>
        {label}
      </label>
      <input key={`${name}-${unit}`} id={name} name={name} type="number" step={step} min={min} defaultValue={v} required className="input" onInput={onInput} />
    </div>
  );
  const plot = (name: string, label: string, m: number) =>
    field(name, `${label} (${unit})`, Number(shown(m, unit)), unit === "cm" || unit === "mm" ? 1 : 0.01, 0, () => setPlotKey(readPlot()));

  return (
    <form ref={formRef} onSubmit={generate} className="card mb-8">
      <h2 className="mb-3 font-medium">New brief</h2>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {plot("plot_width_m", "Plot width", 12)}
        {plot("plot_depth_m", "Plot depth", 15)}
        <div>
          <label className="label" htmlFor="floors">
            Floors
          </label>
          <select id="floors" name="floors" defaultValue="2" className="input">
            <option value="1">Ground only</option>
            <option value="2">Ground + first</option>
          </select>
        </div>
        <div />
        {SIDES.map((s) => (
          <div key={s}>
            <label className="label" htmlFor={s}>
              {LABEL[s]} ({unit})
            </label>
            <input
              id={s}
              name={s}
              type="number"
              step={unit === "cm" || unit === "mm" ? 1 : 0.01}
              min={0}
              className="input"
              placeholder="from rule pack"
              value={value(s)}
              onChange={(e) => setTyped((t) => ({ ...t, [s]: { raw: e.target.value, unit } }))}
            />
          </div>
        ))}
        {field("bedrooms", "Bedrooms", 3, 1, 1)}
        {field("bathrooms", "Bathrooms", 2, 1, 1)}
        <label className="flex items-center gap-2 self-end pb-2 text-sm">
          <input type="checkbox" name="dining" defaultChecked /> Separate dining room
        </label>
      </div>
      <p className="mt-3 text-xs text-stone-500">
        Living room and kitchen are always included. Setbacks start from the smallest the project&apos;s rule pack asks for on this
        plot (provisional); change them if you want more.
      </p>
      {error && (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {error}
        </p>
      )}
      <button className="btn mt-4" disabled={busy}>
        {busy ? "Generating…" : "Generate options"}
      </button>
    </form>
  );
}
