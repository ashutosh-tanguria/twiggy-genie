/**
 * Reproducible Playwright E2E browser smoke spec for Twiggy Genie.
 * Run against a live local or deployed URL:
 *   BASE_URL=http://127.0.0.1:3000 npx playwright test web/e2e/twiggy.spec.ts
 */
import { expect, test } from "@playwright/test";

const BASE_URL = process.env.BASE_URL || "http://127.0.0.1:3000";

test.describe("Twiggy Genie Browser Journeys", () => {
  test("signup, workspace render, safety demos, and mobile responsiveness", async ({ page }) => {
    const email = `e2e_${Date.now()}@example.com`;
    await page.goto(BASE_URL);
    await expect(page.getByText("Twiggy Genie")).toBeVisible();

    // Signup with veg + peanut exclusion in Bengaluru
    await page.fill("#name", "Playwright Diner");
    await page.fill("#email", email);
    await page.fill("#password", "StrongPassword123!");
    await page.click('button[type="submit"]');

    // Workspace loads with context strip & live cart
    await expect(page.getByText("Live Cart")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText("No peanut")).toBeVisible();

    // Open "Try to Break Me" and run Allergy Conflict demo against real backend
    await page.getByRole("button", { name: /Try to Break Me/i }).click();
    await page.getByRole("button", { name: "Run" }).first().click();
    await expect(page.getByText("BLOCKED SAFELY")).toBeVisible({ timeout: 10000 });

    // Verify mobile viewport has zero horizontal overflow
    await page.setViewportSize({ width: 390, height: 844 });
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    );
    expect(overflow).toBeFalsy();
  });
});
