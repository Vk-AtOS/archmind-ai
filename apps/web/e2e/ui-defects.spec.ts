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
