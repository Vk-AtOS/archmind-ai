import { expect, test } from "@playwright/test";

import { projectWithOptions, signIn } from "./helpers";

// Chat sidebar (ARCH-201): ask for a 1 mm change, see what it would do, apply it, land on the new revision.
test("chat proposes a 1 mm wall move, shows the temperature difference and applies it", async ({ page }) => {
  test.skip(!process.env.E2E_EMAIL || !process.env.E2E_PASSWORD, "set E2E_EMAIL and E2E_PASSWORD (make e2e does this)");
  await signIn(page);
  const optionUrl = await projectWithOptions(page, "chat");

  const open = page.getByTestId("chat-open");
  if (await open.isVisible()) await open.click();
  const panel = page.getByTestId("chat-panel");
  await expect(panel).toBeVisible();
  await expect(page.getByTestId("chat-provider")).toHaveText("Built-in assistant (no AI model)");

  await page.getByTestId("chat-input").fill("extend the right wall of the living room by 1 mm");
  await page.getByTestId("chat-send").click();
  const card = page.getByTestId("proposal-card");
  await expect(card).toBeVisible();
  await expect(card).toContainText("Move the right wall of Living out by 1 mm");
  await expect(page.getByTestId("proposal-temperature")).toContainText("Indicative annual mean indoor temperature");
  await expect(page.getByTestId("temperature-display")).not.toHaveText(/^0$/);
  await expect(page.getByTestId("proposal-temperature")).toContainText("Indicative estimate");
  await expect(card).not.toContainText(/compliant|approved|passes/i);
  // nothing is saved yet: this page still has no edited versions
  expect(page.url()).toBe(optionUrl);

  await page.getByTestId("chat-apply").click();
  await page.waitForURL((u) => /\/options\/[0-9a-f-]+$/.test(u.pathname) && u.toString() !== optionUrl);
  await expect(page.getByTestId("revision-line")).toContainText("Revision 2");
  await expect(page.getByTestId("chat-panel")).toBeVisible(); // still open on the new revision
  await expect(page.getByTestId("chat-applied")).toContainText("Applied: Move the right wall of Living out by 1 mm");
  // the new revision starts with the parent's conversation
  await expect(page.getByTestId("chat-user").first()).toContainText("extend the right wall of the living room by 1 mm");
});
