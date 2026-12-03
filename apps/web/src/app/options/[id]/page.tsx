"use client";

import dynamic from "next/dynamic";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import ActualCost from "@/components/ActualCost";
import ChatPanel, { useChatOpen } from "@/components/chat/ChatPanel";
import DemoGuide from "@/components/DemoGuide";
import FeedbackButton from "@/components/FeedbackButton";
import RateLayout from "@/components/RateLayout";
import RevisionPanel from "@/components/RevisionPanel";
import ThermalCard from "@/components/ThermalCard";
import Shell from "@/components/Shell";
import NotFound from "@/components/NotFound";
import { api, errorText, isNotFound, trackEvent } from "@/lib/api";
import { SUMMARY_STYLE } from "@/lib/summary";
import { recordExport, toCsv } from "@/lib/csv";
import { money, type OptionDetail } from "@/lib/types";
import { area, areaLabel, checkText, len, qtyText, rateText, useUnit } from "@/lib/units";

const Model3D = dynamic(() => import("@/components/Model3D"), { ssr: false });

// A pass is green only when its rule is verified; against a provisional rule it stays neutral (ARCH-193).
const RESULT_STYLE = { pass: "text-stone-700", fail: "text-red-700 font-medium", unknown: "text-amber-700" };

export default function OptionPage() {
  const { id } = useParams<{ id: string }>();
  const [opt, setOpt] = useState<OptionDetail | null>(null);
  const [error, setError] = useState("");
  const [missing, setMissing] = useState(false);
  const [notice, setNotice] = useState("");
  const [floor, setFloor] = useState(0);
  const [floor3d, setFloor3d] = useState<number | "all">(0);
  const unit = useUnit();
  const [chatOpen, setChatOpen] = useChatOpen();

  useEffect(() => {
    api<OptionDetail>(`/options/${id}`).then((o) => {
      setOpt(o);
      trackEvent("checks_viewed", o.id); // the checks list is on this page
    }, (e) => (isNotFound(e) ? setMissing(true) : setError(errorText(e))));
  }, [id]);

  if (missing) return <NotFound what="Option" />;
  if (error)
    return (
      <Shell>
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      </Shell>
    );
  if (!opt)
    return (
      <Shell>
        <p className="text-sm text-stone-500">Loading…</p>
      </Shell>
    );

  const est = opt.estimate;

  async function downloadCsv() {
    const rows = [
      ["item", "description", "qty", "unit", "rate", "amount", "currency"],
      ...est.lines.map((l) => [l.item_id, l.description, l.qty, l.unit, l.rate, l.amount, est.currency]),
      ["total", "", "", "", "", est.total, est.currency],
      ["note", est.label, "", "", "", "", ""],
      ["rules", `Rule pack ${opt!.layout.rule_pack} (${opt!.rule_pack_status}): ${opt!.summary_text}`, "", "", "", "", ""],
      ["rates", `Rates: ${est.rate_label}`, "", "", "", "", ""],
    ];
    const csv = toCsv(rows);
    trackEvent("estimate_exported", opt!.id);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = `archmind-${opt!.label}-estimate.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
    try {
      await recordExport(api, opt!.id, "csv", csv);
    } catch (e) {
      setNotice(`Downloaded, but the audit record failed: ${errorText(e)}`);
    }
  }

  return (
    <>
    <div className={chatOpen ? "md:pr-[380px]" : ""}>
    <Shell>
      <div className="flex items-start justify-between">
        <button onClick={() => history.back()} className="text-sm text-stone-500 hover:underline">
          ← Back
        </button>
        <FeedbackButton projectId={opt.project_id} optionId={opt.id} />
      </div>
      <div className="mt-1 mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">{opt.label.replace("option-", "Option ")}</h1>
          <p className={`text-sm ${SUMMARY_STYLE[opt.summary_tone]}`} data-testid="check-summary" data-tone={opt.summary_tone}>
            {opt.summary_text} · rule pack {opt.layout.rule_pack} ({opt.rule_pack_status})
          </p>
          <p className="max-w-3xl text-sm text-amber-800" data-testid="rule-note">
            {opt.rule_note}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a className="btn" href={`/api/v1/options/${opt.id}/model.ifc`} data-testid="download-ifc">
            Download IFC
          </a>
          <button className="btn-secondary" onClick={downloadCsv}>
            Estimate CSV
          </button>
          <a className="btn-secondary" href={`/api/v1/options/${opt.id}/plans/${floor}.svg?units=${unit}&download=true`} data-testid="download-svg">
            Plan SVG
          </a>
          <a className="btn" href={`/options/${opt.id}/interior`} data-testid="interior-link">
            Interior studio
          </a>
          <a className="btn-secondary" href={`/options/${opt.id}/report`} data-testid="report-link">
            Report / PDF
          </a>
        </div>
      </div>

      <DemoGuide page="option" projectId={opt.project_id} />

      <RevisionPanel opt={opt} />

      {notice && (
        <p role="alert" className="mb-4 text-sm text-red-700">
          {notice}
        </p>
      )}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card min-w-0">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="font-medium">Plan</h2>
            {opt.layout.floors.length > 1 && (
              <div className="flex gap-1">
                {opt.layout.floors.map((f) => (
                  <button
                    key={f.level}
                    onClick={() => setFloor(f.level)}
                    className={floor === f.level ? "btn" : "btn-secondary"}
                  >
                    {f.level === 0 ? "Ground" : `Floor ${f.level}`}
                  </button>
                ))}
              </div>
            )}
          </div>
          {/* eslint-disable-next-line @next/next/no-img-element -- server-rendered SVG behind auth */}
          <img src={`/api/v1/options/${opt.id}/plans/${floor}.svg?units=${unit}`} alt={`Plan of floor ${floor}`} className="w-full" />
        </section>
        <section className="card min-w-0">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="font-medium">3D view</h2>
            <div className="flex gap-1" data-testid="floor3d-toggle">
              {[...opt.layout.floors.map((f) => f.level as number | "all"), ...(opt.layout.floors.length > 1 ? ["all" as const] : [])].map(
                (lv) => (
                  <button key={String(lv)} onClick={() => setFloor3d(lv)} className={floor3d === lv ? "btn" : "btn-secondary"}>
                    {lv === "all" ? "Whole house" : lv === 0 ? "Ground" : `Floor ${lv}`}
                  </button>
                ),
              )}
            </div>
          </div>
          <Model3D layout={opt.layout} walls={opt.walls} openings={opt.openings} level={floor3d} />
        </section>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section className="card">
          <h2 className="mb-1 font-medium">Estimate</h2>
          <p className="mb-3 text-xs text-amber-700">{est.label}. Rates: {est.rate_label}. {est.warnings.join(" ")}</p>
          <div className="overflow-x-auto">
          <table className="tbl-gap w-full text-sm">
            <tbody>
              {est.lines.map((l) => (
                <tr key={l.item_id} className="border-b border-stone-100">
                  <td className="py-1">{l.description}</td>
                  <td className="py-1 text-right text-stone-500">
                    {qtyText(l.qty, l.unit, unit)} × {rateText(l.rate, l.unit, unit)}
                  </td>
                  <td className="py-1 text-right">{money(l.amount, est.currency)}</td>
                </tr>
              ))}
              <tr className="font-medium">
                <td className="pt-2">Total</td>
                <td />
                <td className="pt-2 text-right" data-testid="estimate-total">
                  {money(est.total, est.currency)}
                </td>
              </tr>
            </tbody>
          </table>
          </div>
          <p className="mt-3 text-xs text-stone-500">Excludes: {est.exclusions.join(", ")}.</p>
        </section>

        <ActualCost optionId={opt.id} currency={est.currency} />

        <RateLayout optionId={opt.id} />

        <section className="card">
          <h2 className="mb-3 font-medium">Rooms</h2>
          <div className="overflow-x-auto">
          <table className="tbl-gap w-full text-sm">
            <thead className="text-left text-xs text-stone-500">
              <tr>
                <th>Floor</th>
                <th>Room</th>
                <th className="text-right">Size ({unit})</th>
                <th className="text-right">Area ({areaLabel(unit)})</th>
              </tr>
            </thead>
            <tbody>
              {opt.schedule.map((r) => (
                <tr key={`${r.floor}-${r.name}`} className="border-b border-stone-100">
                  <td className="py-1">{r.floor}</td>
                  <td className="py-1">{r.name}</td>
                  <td className="py-1 text-right">
                    {len(r.width_m, unit)} × {len(r.depth_m, unit)}
                  </td>
                  <td className="py-1 text-right">{area(r.area_m2, unit)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </section>

        <section className="card">
          <h2 className="mb-3 font-medium">Quantities</h2>
          <div className="overflow-x-auto">
          <table className="tbl-gap w-full text-sm">
            <tbody>
              {opt.quantities.lines.map((q) => (
                <tr key={q.item_id} className="border-b border-stone-100" title={q.method}>
                  <td className="py-1">{q.description}</td>
                  <td className="py-1 text-right">
                    {qtyText(q.qty, q.unit, unit)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          <p className="mt-2 text-xs text-stone-500">Hover a row for its calculation method.</p>
        </section>

        <section className="card">
          <h2 className="mb-3 font-medium">Checks</h2>
          <div className="max-h-80 overflow-auto">
            <table className="tbl-gap w-full text-sm">
              <tbody>
                {opt.checks.map((c, i) => (
                  <tr key={i} className="border-b border-stone-100">
                    <td className="py-1">{c.rule_id}</td>
                    <td className="py-1 text-stone-500">{c.subject}</td>
                    <td className="py-1 text-right text-stone-500">{checkText(c, unit)}</td>
                    <td className={`py-1 text-right ${c.result === "pass" && c.rule_status === "verified" ? "text-green-700" : RESULT_STYLE[c.result]}`}>{c.result}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <ThermalCard optionId={opt.id} />
      </div>
    </Shell>
    </div>
    <ChatPanel optionId={opt.id} open={chatOpen} setOpen={setChatOpen} />
    </>
  );
}
