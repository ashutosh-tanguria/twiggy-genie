/**
 * Comprehensive Playwright Chromium E2E browser journeys for Twiggy Genie.
 * Runs against a live PostgreSQL-backed FastAPI + Next.js standalone stack.
 *
 * Run:
 *   BASE_URL=http://127.0.0.1:3000 API_URL=http://127.0.0.1:8000 npx playwright test
 */
import { expect, test } from "@playwright/test";
import fs from "fs";
import path from "path";

const BASE_URL = process.env.BASE_URL || "http://127.0.0.1:3000";
const API_URL = process.env.API_URL || "http://127.0.0.1:8000";
const SCREENSHOT_DIR = path.resolve(__dirname, "../../docs/screenshots");

test.beforeAll(() => {
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
});

test.describe("Twiggy Genie Real Chromium Browser Journeys", () => {
  test("full desktop, tablet, and mobile E2E journeys with zero console errors", async ({ page }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    const email = `e2e_${Date.now()}@example.com`;
    const password = "StrongPassword123!";

    // 1. Desktop Auth Screen + Fresh Signup
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(BASE_URL, { waitUntil: "networkidle" });
    await expect(page.getByText("Twiggy Genie")).toBeVisible();
    await expect(page.getByText("SafeCart Active")).toBeVisible();
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "auth-desktop.png"), fullPage: false });

    await page.fill("#name", "Aarav Diner");
    await page.fill("#email", email);
    await page.fill("#password", password);
    await page.click('button[type="submit"]');

    await expect(page.getByText("Live Cart")).toBeVisible({ timeout: 15000 });
    await expect(page.getByText("No peanut").first()).toBeVisible();

    // 2. Logout and Login round-trip
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByRole("tab", { name: "Sign In" })).toBeVisible();
    await page.getByRole("tab", { name: "Sign In" }).click();
    await page.fill("#email", email);
    await page.fill("#password", password);
    await page.click('button[type="submit"]');
    await expect(page.getByText("Live Cart")).toBeVisible({ timeout: 15000 });

    // 3. Profile tab update & persistence across page reload
    await page.getByRole("button", { name: /Profile & Safety/i }).click();
    await expect(page.getByText("Dietary & Delivery Profile")).toBeVisible();
    await page.fill("#p-budget", "700");
    await page.getByRole("button", { name: /Save Profile/i }).click();
    await expect(page.getByText(/Profile v2 saved/i)).toBeVisible({ timeout: 10000 });

    await page.reload({ waitUntil: "networkidle" });
    await expect(page.getByText("Budget ₹700").first()).toBeVisible({ timeout: 15000 });

    // 4. Add safe dish via authenticated session + test quantity controls, stale preview, and confirm/cancel
    const token = await page.evaluate(() => window.sessionStorage.getItem("twiggy_genie_session_token"));
    expect(token).toBeTruthy();

    // Add D0001 (Mysore Masala Dosa, veg, ₹343, no peanut) via real backend cart API
    const addResp = await page.request.post(`${API_URL}/api/cart/items`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { dish_id: "D0001", quantity: 1 },
    });
    expect(addResp.ok()).toBeTruthy();

    await page.reload({ waitUntil: "networkidle" });
    await expect(page.getByText("Mysore Masala Dosa")).toBeVisible({ timeout: 10000 });

    // Generate preview card from live cart
    await page.getByRole("button", { name: /Preview Order · ₹343/i }).click();
    await expect(page.getByText("Order Preview · ConfirmLock")).toBeVisible({ timeout: 10000 });

    // Open all 4 "Try to Break Me" demos & verify BLOCKED SAFELY without touching active cart
    await page.getByRole("button", { name: /Try to Break Me/i }).click();
    const runButtons = page.getByRole("button", { name: "Run" });
    expect(await runButtons.count()).toBe(4);
    for (let i = 0; i < 4; i++) {
      await runButtons.nth(i).click();
      await expect(page.getByText("BLOCKED SAFELY").nth(i)).toBeVisible({ timeout: 10000 });
    }

    // Capture flagship desktop screenshot showing workspace, ConfirmLock card, Live Cart, and Safety Demos
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "workspace-preview-desktop.png"),
      fullPage: false,
    });

    // 5. Modify cart quantity (+1 -> ₹686) and verify previous preview card becomes STALE & disabled!
    await page.getByRole("button", { name: /Increase quantity of Mysore Masala Dosa/i }).click();
    await expect(page.getByText("STALE")).toBeVisible({ timeout: 10000 });
    const staleBtn = page.getByRole("button", { name: /Confirm Order · ₹343/i });
    await expect(staleBtn).toBeDisabled();

    // Generate fresh preview for ₹686 and confirm via deterministic Yes Gate button
    await page.getByRole("button", { name: /Preview Order · ₹686/i }).click();
    const freshConfirm = page.getByRole("button", { name: /Confirm Order · ₹686/i });
    await expect(freshConfirm).toBeEnabled({ timeout: 10000 });
    await freshConfirm.click();

    // Verify live order tracking card appears inline
    await expect(page.getByText(/Order Placed/i).first()).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/Cancel Order/i).first()).toBeVisible();

    // Navigate to Orders tab, screenshot live tracking, and cancel while PLACED/ACCEPTED
    await page.getByRole("button", { name: /Orders \(1\)/i }).click();
    await expect(page.getByText("Live Tracking & Orders")).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "orders-tracking-desktop.png"),
      fullPage: false,
    });

    await page.getByRole("button", { name: /Cancel Order/i }).first().click();
    await expect(page.getByText("CANCELLED").first()).toBeVisible({ timeout: 10000 });

    // 6. High-Value (> ₹2,000) two-step confirmation journey
    await page.getByRole("button", { name: /Genie Chat/i }).click();
    // Raise order budget ceiling to ₹4,000 via live cart UI
    await page.getByRole("button", { name: /Adjust order budget ceiling/i }).click();
    const budgetBox = page.locator('aside input[type="number"]');
    await budgetBox.fill("4000");
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page.getByText("Budget: ₹4000").first()).toBeVisible({ timeout: 10000 });

    // Add 7x Mysore Masala Dosa = ₹2,401 (> ₹2,000)
    const hvAdd = await page.request.post(`${API_URL}/api/cart/items`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { dish_id: "D0001", quantity: 7 },
    });
    expect(hvAdd.ok()).toBeTruthy();
    await page.reload({ waitUntil: "networkidle" });

    await page.getByRole("button", { name: /Preview High-Value Order · ₹2401/i }).click();
    await expect(page.getByText(/High-Value Order Protection/i)).toBeVisible({ timeout: 10000 });
    // Step 1 click does NOT place order — unlocks Step 2 button
    await page.getByRole("button", { name: /Review & Approve Step 1/i }).click();
    const step2Btn = page.getByRole("button", { name: /Confirm High-Value Order \(₹2401\)/i });
    await expect(step2Btn).toBeVisible({ timeout: 10000 });
    await step2Btn.click();
    await expect(page.getByText(/Orders \(2\)/i)).toBeVisible({ timeout: 10000 });

    // 7. Connect via MCP modal verification
    await page.getByRole("button", { name: /Connect via MCP/i }).click();
    await expect(page.getByText("Connect via Remote MCP")).toBeVisible();
    await expect(page.getByText(/http:\/\/(localhost|127\.0\.0\.1):8000\/mcp/).first()).toBeVisible();
    await page.locator("div.fixed button").first().click();

    // 8. Multi-viewport responsive checks (1024x768, 390x844, 360x800) with zero horizontal overflow
    await page.getByRole("button", { name: /New Order Chat/i }).click();
    await page.request.post(`${API_URL}/api/cart/items`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { dish_id: "D0001", quantity: 1 },
    });
    await page.reload({ waitUntil: "networkidle" });

    for (const vp of [
      { width: 1024, height: 768, name: "tablet" },
      { width: 390, height: 844, name: "mobile" },
      { width: 360, height: 800, name: "small-mobile" },
    ]) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.waitForTimeout(200);
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > document.documentElement.clientWidth
      );
      expect(overflow, `Horizontal overflow detected at ${vp.name} (${vp.width}x${vp.height})`).toBeFalsy();
      if (vp.name === "mobile") {
        await page.screenshot({
          path: path.join(SCREENSHOT_DIR, "workspace-mobile.png"),
          fullPage: false,
        });
      }
    }

    // Open mobile cart bottom sheet at 390x844 and verify item + preview button visible
    await page.setViewportSize({ width: 390, height: 844 });
    await page.locator("header").getByRole("button", { name: /Cart \(1\)/i }).click();
    await expect(page.getByRole("button", { name: /Preview Order · ₹343/i })).toBeVisible();
    await page.locator("div.fixed button").first().click();

    // 9. Provider error recovery in chat UI (cart preserved + Retry button visible when no LLM key configured)
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.fill('input[placeholder*="Ask in English or Hinglish"]', "Bhai spicy veg khana under 350");
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(page.getByText(/Your cart and safety settings are unchanged/i)).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole("button", { name: /Retry request/i })).toBeVisible();
    // Deterministic chat restriction updated budget to ₹350 & cart still preserved with 1 item!
    await expect(page.getByText("Budget ₹350").first()).toBeVisible();
    await expect(page.getByText("1 item").first()).toBeVisible();

    // Filter out expected benign browser SSE abort warnings only if any; assert 0 console/page errors
    expect(pageErrors, `Uncaught page errors: ${pageErrors.join("; ")}`).toEqual([]);
    expect(
      consoleErrors.filter((e) => !e.includes("net::ERR_ABORTED")),
      `Browser console errors: ${consoleErrors.join("; ")}`
    ).toEqual([]);
  });
});
