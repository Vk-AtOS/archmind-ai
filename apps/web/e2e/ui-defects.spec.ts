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
