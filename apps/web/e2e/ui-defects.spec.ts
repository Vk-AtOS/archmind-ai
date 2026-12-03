import { expect, test } from "@playwright/test";

import { email, password, projectWithOptions, signIn } from "./helpers";

// ARCH-196 / ARCH-194: defects a browser check found on top of the golden path.
test.beforeEach(() => test.skip(!email || !password, "set E2E_EMAIL and E2E_PASSWORD (make e2e does this)"));

test("report summary reads as sentences: one full stop, no '..'", async ({ page }) => {
  await signIn(page);
  await projectWithOptions(page, "summary");
  await page.getByTestId("report-link").click();
  const summary = page.locator("section", { has: page.getByRole("heading", { name: "Summary" }) }).locator("p");
  await expect(summary).toContainText("Not checked by an architect. Indicative cost");
  await expect(summary).not.toContainText("..");
});

test("phone width: tables scroll inside their card, the page does not, and columns have a gap", async ({ page }) => {
  await signIn(page);
  const optionUrl = await projectWithOptions(page, "phone");
  await page.setViewportSize({ width: 390, height: 844 });
  for (const url of [optionUrl, `${optionUrl}/report`]) {
    await page.goto(url);
    await expect(page.getByText("Rule checks").or(page.getByRole("heading", { name: "Checks" })).first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth), url).toBeLessThanOrEqual(390);
    // The result word sits clear of the measured / limit figures before it.
    const row = page.locator("tr", { hasText: "setback.front.min" }).first();
    const gap = await row.evaluate((tr) => {
      const text = (c: Element) => {
        const r = document.createRange();
        r.selectNodeContents(c);
        return r.getBoundingClientRect(); // the text itself, not the padded cell
      };
      return text(tr.children[3]).left - text(tr.children[2]).right;
    });
    expect(gap, url).toBeGreaterThanOrEqual(8);
  }
});

// One clear not-found page for a missing record, whatever the id looks like (PR #36 did it for valid ids).
const MISSING = "00000000-0000-4000-8000-000000000000";
for (const [path, what] of [
  [`/projects/${MISSING}`, "Project"],
  ["/projects/not-a-uuid", "Project"],
  [`/options/${MISSING}`, "Option"],
  ["/options/not-a-uuid", "Option"],
  [`/options/${MISSING}/report`, "Option"],
  [`/options/${MISSING}/interior`, "Option"],
  ["/options/not-a-uuid/report", "Option"],
  ["/options/not-a-uuid/interior", "Option"],
]) {
  test(`not found: ${path}`, async ({ page }) => {
    await signIn(page);
    await page.goto(path);
    await expect(page.getByRole("heading", { name: `${what} not found` })).toBeVisible();
    await expect(page.getByRole("link", { name: "Back to projects" })).toBeVisible();
    // No page frame, no forms, no admin buttons, and no bare API message.
    await expect(page.locator("header")).toHaveCount(0);
    await expect(page.locator("form")).toHaveCount(0);
    await expect(page.getByRole("button", { name: /Delete|Sign out|Generate/ })).toHaveCount(0);
    await expect(page.getByText(/not found$/i).filter({ hasNotText: "It may" })).toHaveCount(1); // the heading only
  });
}

// Role gating: each role sees only the controls the API lets it use (CAN in security.py, mirrored in lib/roles.ts).
const ROLES = {
  viewer: { newProject: false, newBrief: false, rate: false, deleteAndZip: false, pilot: false },
  contributor: { newProject: false, newBrief: true, rate: false, deleteAndZip: false, pilot: false },
  project_manager: { newProject: true, newBrief: true, rate: true, deleteAndZip: false, pilot: false },
  reviewer: { newProject: false, newBrief: false, rate: true, deleteAndZip: false, pilot: false },
  admin: { newProject: true, newBrief: true, rate: true, deleteAndZip: true, pilot: true },
} as const;

test("each role sees only the controls it can use", async ({ page, browser }) => {
  test.setTimeout(180_000);
  await signIn(page);
  const optionUrl = await projectWithOptions(page, "roles");
  const projectUrl = await page.evaluate(
    (id) => fetch(`/api/v1/options/${id}`).then((r) => r.json()).then((o) => `/projects/${o.project_id}`),
    optionUrl.split("/").pop(),
  );
  const pw = `pw-${Date.now()}-correct-horse`;
  for (const [role, want] of Object.entries(ROLES)) {
    let login = email!;
    if (role !== "admin") {
      login = `${role}-${Date.now()}@example.com`;
      const made = await page.evaluate(
        async ([e, r, p]) => (await fetch("/api/v1/users", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email: e, name: r, role: r, temporary_password: p }) })).status,
        [login, role, pw],
      );
      expect(made, role).toBe(201);
    }
    const ctx = await browser.newContext({ baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000" });
    const p = await ctx.newPage();
    await p.goto("/login");
    await p.getByLabel("Email").fill(login);
    await p.getByLabel("Password").fill(role === "admin" ? password! : pw);
    await p.getByRole("button", { name: "Sign in" }).click();
    await expect(p).toHaveURL(/\/projects$/);
    await expect(p.getByRole("heading", { name: "Projects" })).toBeVisible();
    await expect(p.getByRole("button", { name: "New project" }), `${role}: New project`).toHaveCount(want.newProject ? 1 : 0);
    await expect(p.getByRole("link", { name: "Pilot feedback" }), `${role}: Pilot link`).toHaveCount(want.pilot ? 1 : 0);

    await p.goto(projectUrl);
    await expect(p.getByTestId("rule-note")).toBeVisible();
    await expect(p.getByTestId("option-card").first()).toBeVisible();
    await expect(p.getByRole("button", { name: "Generate options" }), `${role}: New brief`).toHaveCount(want.newBrief ? 1 : 0);
    await expect(p.getByLabel("Cost rates"), `${role}: cost rates`).toHaveCount(want.newProject ? 1 : 0);
    await expect(p.getByRole("button", { name: "Delete project…" }), `${role}: delete`).toHaveCount(want.deleteAndZip ? 1 : 0);
    await expect(p.getByRole("link", { name: "Download all data (zip)" }), `${role}: zip`).toHaveCount(want.deleteAndZip ? 1 : 0);

    await p.goto(optionUrl);
    await expect(p.getByTestId("check-summary")).toBeVisible();
    await expect(p.getByRole("button", { name: "Save rating" }), `${role}: rating`).toHaveCount(want.rate ? 1 : 0);
    await ctx.close();
  }
});
