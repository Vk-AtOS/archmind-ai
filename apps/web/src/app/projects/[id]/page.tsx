"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import BriefForm from "@/components/BriefForm";
import DemoGuide from "@/components/DemoGuide";
import FeedbackButton from "@/components/FeedbackButton";
import { RatePicker } from "@/components/RateTables";
import Shell from "@/components/Shell";
import NotFound from "@/components/NotFound";
import { api, errorText, isNotFound } from "@/lib/api";
import { SUMMARY_STYLE } from "@/lib/summary";
import { can, useMe } from "@/lib/roles";
import { type BriefOut, money, type Project } from "@/lib/types";
import { areaU, lenU, useUnit } from "@/lib/units";

export default function ProjectPage() {
  const { id } = useParams<{ id: string }>();
  const [project, setProject] = useState<Project | null>(null);
  const [briefs, setBriefs] = useState<BriefOut[] | null>(null);
  const [error, setError] = useState("");
  const [missing, setMissing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [typed, setTyped] = useState("");
  const router = useRouter();
  const unit = useUnit();

  const role = useMe()?.role;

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
      isNotFound(e) ? setMissing(true) : setError(errorText(e)),
    );
  }, [id]);
  // Estimates on the cards depend on the project's rates, so they reload when the rates change.
  useEffect(() => {
    if (!rateTable) return;
    api<BriefOut[]>(`/projects/${id}/briefs`).then(setBriefs, (e) => setError(errorText(e)));
  }, [id, rateTable]);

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

      <DemoGuide page="project" projectId={id} />

      {project && can(role, "create_project") && <RatePicker project={project} onChange={setProject} />}

      <div className="mb-6 flex flex-wrap items-center gap-2" data-testid="project-data">
        <a className="btn-secondary" href={`/api/v1/projects/${id}/export.json`}>
          Export JSON
        </a>
        {can(role, "manage_users") && (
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

      {error && (
        <p role="alert" className="mb-4 text-sm text-red-700">
          {error}
        </p>
      )}

      {can(role, "create_brief") && <BriefForm projectId={id} onCreated={(created) => setBriefs((b) => [created, ...(b ?? [])])} />}

      <h2 className="mb-3 font-medium">Briefs and options</h2>
      {briefs === null ? (
        <p className="text-sm text-stone-500">Loading…</p>
      ) : briefs.length === 0 ? (
        <p className="text-sm text-stone-500">No briefs yet.{can(role, "create_brief") && " Fill in the form above to generate design options."}</p>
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
