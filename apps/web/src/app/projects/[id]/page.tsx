"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import DemoGuide from "@/components/DemoGuide";
import FeedbackButton from "@/components/FeedbackButton";
import { RatePicker } from "@/components/RateTables";
import Shell from "@/components/Shell";
import NotFound from "@/components/NotFound";
import { api, ApiError, errorText } from "@/lib/api";
import { SUMMARY_STYLE } from "@/lib/summary";
import { type BriefOut, type Me, money, type Project } from "@/lib/types";
import { areaU, fromUnit, lenU, toUnit, useUnit } from "@/lib/units";

const num = (f: FormData, k: string) => Number(f.get(k));

export default function ProjectPage() {
  const { id } = useParams<{ id: string }>();
  const [project, setProject] = useState<Project | null>(null);
  const [briefs, setBriefs] = useState<BriefOut[] | null>(null);
  const [error, setError] = useState("");
  const [missing, setMissing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [me, setMe] = useState<Me | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [typed, setTyped] = useState("");
  const router = useRouter();
  const unit = useUnit();
  const metres = (f: FormData, k: string) => Math.round(fromUnit(num(f, k), unit) * 1000) / 1000;

  useEffect(() => {
    api<Me>("/me").then(setMe, () => undefined);
  }, []);

  // Deleting needs the project's name typed in (ARCH-94); the server checks it again.
  async function deleteProject() {
    setBusy(true);
    setError("");
    try {
      await api(`/projects/${id}`, { method: "DELETE", body: { confirm: typed } });
      router.push("/projects");
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  const rateTable = project?.rate_table;
  useEffect(() => {
    api<Project>(`/projects/${id}`).then(setProject, (e) =>
      e instanceof ApiError && e.status === 404 ? setMissing(true) : setError(errorText(e)),
    );
  }, [id]);
  // Estimates on the cards depend on the project's rates, so they reload when the rates change.
  useEffect(() => {
    if (!rateTable) return;
    api<BriefOut[]>(`/projects/${id}/briefs`).then(setBriefs, (e) => setError(errorText(e)));
  }, [id, rateTable]);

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
    const brief = {
      plot_width_m: metres(f, "plot_width_m"),
      plot_depth_m: metres(f, "plot_depth_m"),
      setbacks: { front: metres(f, "front"), rear: metres(f, "rear"), left: metres(f, "left"), right: metres(f, "right") },
      floors: num(f, "floors"),
      rooms,
    };
    setBusy(true);
    setError("");
    try {
      const created = await api<BriefOut>(`/projects/${id}/briefs`, { method: "POST", body: brief });
      setBriefs((b) => [created, ...(b ?? [])]);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  // Lengths are typed in the chosen unit and sent to the API in metres. Defaults round UP so that
  // 3 m shows as 9.85 ft (3.0023 m), not 9.84 ft (2.9992 m), which would fail a 3 m minimum setback.
  const lengthField = (name: string, label: string, metresValue: number) =>
    field(name, `${label} (${unit})`, Math.ceil(toUnit(metresValue, unit) * 100 - 1e-9) / 100, unit === "cm" || unit === "mm" ? 1 : 0.01);
  const field = (name: string, label: string, value: number, step = 0.1, min = 0) => (
    <div>
      <label className="label" htmlFor={name}>
        {label}
      </label>
      <input key={`${name}-${unit}`} id={name} name={name} type="number" step={step} min={min} defaultValue={value} required className="input" />
    </div>
  );

  if (missing) return <NotFound what="Project" />;
  return (
    <Shell>
      <div className="flex items-start justify-between">
        <Link href="/projects" className="text-sm text-stone-500 hover:underline">
          ← Projects
        </Link>
        <FeedbackButton projectId={id} />
      </div>
      <h1 className="mt-1 text-xl font-semibold">{project?.name ?? "…"}</h1>
      <p className="text-sm text-stone-500">
        {project?.location || "No location"} · rule pack {project?.rule_pack} ({project?.rule_pack_status})
      </p>
      <p className="mb-6 text-sm text-amber-800" data-testid="rule-note">
        {project?.rule_note}
      </p>

      <DemoGuide page="project" />

      {project && <RatePicker project={project} onChange={setProject} />}

      <div className="mb-6 flex flex-wrap items-center gap-2" data-testid="project-data">
        <a className="btn-secondary" href={`/api/v1/projects/${id}/export.json`}>
          Export JSON
        </a>
        {me?.role === "admin" && (
          <>
            <a className="btn-secondary" href={`/api/v1/projects/${id}/archive.zip`}>
              Download all data (zip)
            </a>
            <button className="btn-secondary text-red-700" onClick={() => setConfirming((c) => !c)}>
              Delete project…
            </button>
          </>
        )}
      </div>
      {confirming && project && (
        <div className="card mb-6 border-red-300" role="alertdialog" aria-label="Delete project">
          <p className="text-sm">
            This permanently deletes the project, its briefs, options, ratings, costs and interiors. It cannot be undone.
            Download the archive first if you need a copy. Type the project name <strong>{project.name}</strong> to confirm.
          </p>
          <input className="input mt-2" value={typed} onChange={(e) => setTyped(e.target.value)} aria-label="Project name" />
          <button className="btn mt-2" disabled={busy || typed !== project.name} onClick={deleteProject}>
            Delete permanently
          </button>
        </div>
      )}

      <form onSubmit={generate} className="card mb-8">
        <h2 className="mb-3 font-medium">New brief</h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {lengthField("plot_width_m", "Plot width", 12)}
          {lengthField("plot_depth_m", "Plot depth", 15)}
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
          {lengthField("front", "Front setback", 3)}
          {lengthField("rear", "Rear setback", 1.5)}
          {lengthField("left", "Left setback", 1)}
          {lengthField("right", "Right setback", 1)}
          {field("bedrooms", "Bedrooms", 3, 1, 1)}
          {field("bathrooms", "Bathrooms", 2, 1, 1)}
          <label className="flex items-center gap-2 self-end pb-2 text-sm">
            <input type="checkbox" name="dining" defaultChecked /> Separate dining room
          </label>
        </div>
        <p className="mt-3 text-xs text-stone-500">Living room and kitchen are always included.</p>
        {error && (
          <p role="alert" className="mt-3 text-sm text-red-700">
            {error}
          </p>
        )}
        <button className="btn mt-4" disabled={busy}>
          {busy ? "Generating…" : "Generate options"}
        </button>
      </form>

      <h2 className="mb-3 font-medium">Briefs and options</h2>
      {briefs === null ? (
        <p className="text-sm text-stone-500">Loading…</p>
      ) : briefs.length === 0 ? (
        <p className="text-sm text-stone-500">No briefs yet. Fill in the form above to generate design options.</p>
      ) : (
        briefs.map((b) => (
          <section key={b.id} className="mb-6">
            <p className="mb-2 text-xs text-stone-500">
              Brief {new Date(b.created_at).toLocaleString()} · plot {lenU(Number(b.data.plot_width_m), unit)} × {lenU(Number(b.data.plot_depth_m), unit)}
            </p>
            <ul className="grid gap-3 sm:grid-cols-3">
              {b.options.map((o) => (
                <li key={o.id}>
                  <Link href={`/options/${o.id}`} className="card block hover:border-stone-400" data-testid="option-card">
                    <div className="font-medium">{o.label.replace("option-", "Option ")}</div>
                    <div className="mt-1 text-sm">
                      Score {o.score.toFixed(2)} · {areaU(o.built_up_m2, unit)} built-up
                    </div>
                    <div className="text-sm">{money(o.estimate_total, o.currency)} indicative</div>
                    <div className={`mt-2 text-xs ${SUMMARY_STYLE[o.summary_tone]}`} data-tone={o.summary_tone}>
                      {o.summary_text}
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ))
      )}
    </Shell>
  );
}
