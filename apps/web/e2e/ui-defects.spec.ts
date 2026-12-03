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
