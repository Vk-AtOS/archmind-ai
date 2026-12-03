"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";

// Light guide for the seeded sample projects (ARCH-107). Shown only on those projects, not on projects
// people made in the demo organisation (ARCH-196); dismissible, and it can be brought back from the link that replaces it.
const STEPS = {
  project: [
    { id: "brief", title: "1. Brief", text: "Each sample project already has a brief: plot size, setbacks, floors and rooms. Change the form and generate again to see how the options change." },
    { id: "options", title: "2. Options", text: "The cards below are generated layout options for that brief. Open one to see its plans, 3D view, checks and estimate." },
  ],
  option: [
    { id: "checks", title: "3. Checks", text: "The Checks table compares the layout with provisional rule values. A pass is not a statement about any law or permit." },
    { id: "3d", title: "4. 3D", text: "The 3D view shows the same walls and openings as the plan. Switch floors or show the whole house." },
    { id: "estimate", title: "5. Estimate", text: "The estimate multiplies measured quantities by sample rates. It is partial and indicative only." },
  ],
} as const;

const LIMITS = [
  "Rules are provisional and have not been reviewed by a local professional.",
  "There is no parking check.",
  "Costs use sample rates and cover only part of a build.",
];

const KEY = "archmind.demoGuide.dismissed";

export default function DemoGuide({ page, projectId }: { page: keyof typeof STEPS; projectId: string }) {
  const [demo, setDemo] = useState(false);
  const [hidden, setHidden] = useState(true);

  useEffect(() => {
    setHidden(localStorage.getItem(KEY) === "1");
    api<{ sample: boolean }>(`/projects/${projectId}/sample`).then((r) => setDemo(r.sample), () => undefined);
  }, [projectId]);

  if (!demo) return null;
  const set = (v: boolean) => {
    localStorage.setItem(KEY, v ? "1" : "0");
    setHidden(v);
  };
  if (hidden)
    return (
      <button className="mb-4 text-xs text-stone-500 underline" onClick={() => set(false)} data-testid="demo-guide-show">
        Show the sample guide
      </button>
    );
  return (
    <aside className="card mb-6 border-sky-200 bg-sky-50" data-testid="demo-guide" aria-label="Sample project guide">
      <div className="flex items-start justify-between gap-3">
        <h2 className="font-medium">Sample project guide</h2>
        <button className="btn-secondary" onClick={() => set(true)} data-testid="demo-guide-dismiss">
          Dismiss
        </button>
      </div>
      <ol className="mt-2 space-y-1 text-sm">
        {STEPS[page].map((s) => (
          <li key={s.id}>
            <span className="font-medium">{s.title}:</span> {s.text}
          </li>
        ))}
      </ol>
      <ul className="mt-3 list-disc pl-5 text-xs text-amber-800">
        {LIMITS.map((l) => (
          <li key={l}>{l}</li>
        ))}
      </ul>
    </aside>
  );
}
