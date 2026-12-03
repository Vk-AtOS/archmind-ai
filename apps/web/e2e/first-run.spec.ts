import { expect, type Page, test } from "@playwright/test";

// ARCH-196: a first brief for the common plot sizes gets options with the setback fields left alone.
// The Bengaluru rule pack decides the starting setbacks for the entered plot; nothing here types them.
const email = process.env.E2E_EMAIL;
const password = process.env.E2E_PASSWORD;

async function projectWithBengaluruRules(page: Page, label: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email!);
  await page.getByLabel("Password").fill(password!);
  await page.getByRole("button", { name: "Sign in" }).click();
  const name = `E2E ${label} ${Date.now()}`;
  await page.getByLabel("Project name").fill(name);
  await page.getByLabel("Building rules").selectOption("bengaluru-residential-v0");
  await page.getByRole("button", { name: "New project" }).click();
  await page.getByRole("link", { name: new RegExp(name) }).click();
  await page.getByTestId("units").selectOption("ft");
}

for (const [width, depth] of [
  [30, 40],
  [30, 50],
  [40, 60],
]) {
  test(`${width}x${depth} ft plot, 1 to 3 bedrooms: options with the setbacks untouched`, async ({ page }) => {
    test.skip(!email || !password, "set E2E_EMAIL and E2E_PASSWORD (make e2e does this)");
    await projectWithBengaluruRules(page, `${width}x${depth}`);
    for (const bedrooms of [1, 2, 3]) {
      await page.getByLabel("Plot width (ft)").fill(String(width));
      await page.getByLabel("Plot depth (ft)").fill(String(depth));
      await page.getByLabel("Bedrooms").fill(String(bedrooms));
      // The fields show what the rule pack asks for on this plot (a number, not empty), and are never typed into here.
      await expect(page.getByLabel("Front setback (ft)")).toHaveValue(/^\d+(\.\d+)?$/);
      await page.getByRole("button", { name: "Generate options" }).click();
      await expect(page.getByTestId("option-card")).toHaveCount(3 * bedrooms);
      await expect(page.getByRole("alert").filter({ hasText: /no layout/ })).toHaveCount(0);
    }
  });
}

test("setbacks start from the rule pack and can still be overridden", async ({ page }) => {
  test.skip(!email || !password, "set E2E_EMAIL and E2E_PASSWORD (make e2e does this)");
  await projectWithBengaluruRules(page, "override");
  await page.getByLabel("Plot width (ft)").fill("30");
  await page.getByLabel("Plot depth (ft)").fill("40");
  // Table 8, plots of 60 to 150 sq m: 0.9 m front is 2.95 ft, shown rounded up.
  await expect(page.getByLabel("Front setback (ft)")).toHaveValue("2.96");
  // Typing in a field keeps the value; a plot change then leaves it alone.
  await page.getByLabel("Left setback (ft)").fill("9");
  await page.getByLabel("Plot depth (ft)").fill("50");
  await expect(page.getByLabel("Left setback (ft)")).toHaveValue("9");
  // Too large for the plot: the refusal names the setbacks and the pack's own figures.
  await page.getByLabel("Front setback (ft)").fill("10");
  await page.getByRole("button", { name: "Generate options" }).click();
  await expect(page.getByRole("alert").filter({ hasText: /reduce the setbacks/ })).toContainText("rule pack asks for only");
});
