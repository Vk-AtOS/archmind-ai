import { expect, type Page } from "@playwright/test";

export const email = process.env.E2E_EMAIL;
export const password = process.env.E2E_PASSWORD;

export async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email!);
  await page.getByLabel("Password").fill(password!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/projects$/);
}

/** A new project with default form values and its first brief generated; returns the option page URL. */
export async function projectWithOptions(page: Page, label: string): Promise<string> {
  const name = `E2E ${label} ${Date.now()}`;
  await page.getByLabel("Project name").fill(name);
  await page.getByRole("button", { name: "New project" }).click();
  await page.getByRole("link", { name: new RegExp(name) }).click();
  await page.getByRole("button", { name: "Generate options" }).click();
  await page.getByTestId("option-card").first().click();
  await expect(page.getByTestId("check-summary")).toBeVisible();
  return page.url();
}
