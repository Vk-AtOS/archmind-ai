"use client";

import { useEffect, useState } from "react";

import { api, errorText } from "@/lib/api";

type Compass = "N" | "E" | "S" | "W";
type Source = { id: string; title: string; url: string; opened: boolean; note: string };
type Figure = { id: string; name: string; value: number | number[]; unit: string; verified: boolean; note: string };
type Month = { month: number; outdoor_c: number; indoor_c: number; rise_k: number };
type Thermal = {
  label: string;
  orientation: { front_faces: Compass; assumed: boolean; note: string };
  heat_loss_w_k: Record<string, number>;
  heat_loss_total_w_k: number;
  months: Month[];
  annual: { outdoor_mean_c: number; indoor_mean_c: number; indoor_max_c: number; indoor_min_c: number };
  simplifications: string[];
  assumptions: { figure: Figure; source: Source }[];
  unverified_figures: string[];
};

const SIDES: Compass[] = ["N", "E", "S", "W"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const ELEMENT_NAMES: Record<string, string> = {
  walls: "Walls",
  windows: "Windows",
  doors: "Doors",
  roof: "Roof",
  floor: "Floor on ground",
  ventilation: "Ventilation and infiltration",
};

const t1 = (v: number) => v.toFixed(1); // rounding happens only here, at display

function figureValue(f: Figure): string {
  return Array.isArray(f.value) ? f.value.join(", ") : String(f.value);
}

function Chart({ months }: { months: Month[] }) {
  const W = 360;
  const H = 150;
  const pad = { l: 30, r: 8, t: 8, b: 20 };
  const all = months.flatMap((m) => [m.outdoor_c, m.indoor_c]);
  const lo = Math.floor(Math.min(...all) - 1);
  const hi = Math.ceil(Math.max(...all) + 1);
  const x = (i: number) => pad.l + (i * (W - pad.l - pad.r)) / 11;
  const y = (v: number) => pad.t + ((hi - v) * (H - pad.t - pad.b)) / (hi - lo);
  const line = (pick: (m: Month) => number) => months.map((m, i) => `${x(i).toFixed(1)},${y(pick(m)).toFixed(1)}`).join(" ");
  const ticks = [lo, Math.round((lo + hi) / 2), hi];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Outdoor and estimated indoor mean temperature by month">
      {ticks.map((v) => (
        <g key={v}>
          <line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} stroke="#e7e5e4" />
          <text x={pad.l - 4} y={y(v) + 3} fontSize="9" textAnchor="end" fill="#78716c">
            {v}
          </text>
        </g>
      ))}
      {MONTHS.map((m, i) => (
        <text key={m} x={x(i)} y={H - 6} fontSize="8" textAnchor="middle" fill="#78716c">
          {m[0]}
        </text>
      ))}
      <polyline points={line((m) => m.outdoor_c)} fill="none" stroke="#2563eb" strokeWidth="2" />
      <polyline points={line((m) => m.indoor_c)} fill="none" stroke="#c2410c" strokeWidth="2" />
    </svg>
  );
}

export default function ThermalCard({ optionId }: { optionId: string }) {
  const [side, setSide] = useState<Compass | null>(null); // null: not chosen, the model assumes south
  const [data, setData] = useState<Thermal | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    api<Thermal>(`/options/${optionId}/thermal${side ? `?front_faces=${side}` : ""}`).then(
      (d) => live && (setData(d), setError("")),
      (e) => live && setError(errorText(e)),
    );
    return () => {
      live = false;
    };
  }, [optionId, side]);

  const total = data?.heat_loss_total_w_k ?? 1;
  return (
    <section className="card min-w-0 lg:col-span-2" data-testid="thermal-card">
      <h2 className="mb-1 font-medium">Indoor temperature (indicative)</h2>
      <p className="mb-3 text-xs text-amber-700">
        Indicative estimate from a simplified steady-state model; not a comfort, energy or code assessment.
      </p>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      {!data && !error && <p className="text-sm text-stone-500">Loading…</p>}
      {data && (
        <div className="grid min-w-0 gap-6 lg:grid-cols-2">
          <div className="min-w-0">
            <div className="mb-2 flex flex-wrap items-center gap-1 text-sm">
              <span className="mr-1">Front of the plot faces</span>
              {SIDES.map((s) => (
                <button
                  key={s}
                  onClick={() => setSide(s)}
                  className={data.orientation.front_faces === s ? "btn" : "btn-secondary"}
                  aria-pressed={data.orientation.front_faces === s}
                  data-testid={`thermal-side-${s}`}
                >
                  {s}
                </button>
              ))}
            </div>
            <p className="mb-2 text-xs text-stone-500" data-testid="thermal-orientation-note">
              {data.orientation.assumed ? "Assumed: " : ""}
              {data.orientation.note}
            </p>
            <Chart months={data.months} />
            <p className="mb-2 text-xs text-stone-500">
              <span className="text-blue-600">Outdoor mean</span> and <span className="text-orange-700">estimated indoor mean</span>, °C. Year: outdoor{" "}
              {t1(data.annual.outdoor_mean_c)}, indoor {t1(data.annual.indoor_mean_c)} (range {t1(data.annual.indoor_min_c)} to {t1(data.annual.indoor_max_c)}).
            </p>
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-stone-500">
                <tr>
                  <th>Month</th>
                  <th className="text-right">Outdoor °C</th>
                  <th className="text-right">Indoor °C</th>
                  <th className="text-right">Rise K</th>
                </tr>
              </thead>
              <tbody>
                {data.months.map((m) => (
                  <tr key={m.month} className="border-b border-stone-100">
                    <td className="py-0.5">{MONTHS[m.month - 1]}</td>
                    <td className="py-0.5 text-right">{t1(m.outdoor_c)}</td>
                    <td className="py-0.5 text-right">{t1(m.indoor_c)}</td>
                    <td className="py-0.5 text-right text-stone-500">{t1(m.rise_k)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="min-w-0">
            <h3 className="mb-1 text-sm font-medium">Heat loss, {t1(total)} W/K in total</h3>
            <ul className="mb-4 space-y-1 text-sm">
              {Object.entries(data.heat_loss_w_k).map(([k, v]) => (
                <li key={k}>
                  <div className="flex justify-between gap-2">
                    <span>{ELEMENT_NAMES[k] ?? k}</span>
                    <span className="text-stone-500">
                      {t1(v)} W/K ({Math.round((100 * v) / total)}%)
                    </span>
                  </div>
                  <div className="h-1.5 rounded bg-stone-100">
                    <div className="h-1.5 rounded bg-stone-500" style={{ width: `${(100 * v) / total}%` }} />
                  </div>
                </li>
              ))}
            </ul>
            <details className="text-sm" data-testid="thermal-assumptions">
              <summary className="cursor-pointer font-medium">Assumptions and sources</summary>
              <p className="mt-2 text-xs text-amber-800">
                {data.unverified_figures.length} of {data.assumptions.length} figures are placeholders or unverified and are marked so.
              </p>
              <ul className="mt-2 space-y-2 text-xs">
                {data.assumptions.map(({ figure: f, source: s }) => (
                  <li key={f.id} className="[overflow-wrap:anywhere] border-b border-stone-100 pb-1">
                    <span className="font-medium">{f.name}</span>: {figureValue(f)} {f.unit}
                    {!f.verified && <span className="ml-1 rounded bg-amber-100 px-1 text-amber-800">unverified</span>}
                    <br />
                    <span className="text-stone-500">
                      Source:{" "}
                      {s.url ? (
                        <a href={s.url} className="underline" target="_blank" rel="noreferrer">
                          {s.title}
                        </a>
                      ) : (
                        s.title
                      )}
                      {s.opened ? "" : " (source not opened)"}
                    </span>
                    {f.note && <span className="block text-stone-500">{f.note}</span>}
                  </li>
                ))}
              </ul>
              <h4 className="mt-3 text-xs font-medium">What the model leaves out</h4>
              <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-stone-600">
                {data.simplifications.map((s) => (
                  <li key={s} className="[overflow-wrap:anywhere]">
                    {s}
                  </li>
                ))}
              </ul>
            </details>
          </div>
        </div>
      )}
    </section>
  );
}
