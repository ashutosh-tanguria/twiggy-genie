/**
 * Comprehensive Playwright Chromium E2E browser journeys for Twiggy Genie V2.0.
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

test.describe("Twiggy Genie V2.0 Real Chromium Browser Journeys", () => {
  test("full desktop, tablet, and mobile E2E journeys covering Optimizer, What-If, Decision Receipt, Genie Shield 8/8, Genie Connect, Group Dining, Compass, Memory, and ConfirmLock", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    const email = `e2e_v20_${Date.now()}@example.com`;
    const password = "StrongPassword123!";

    // 1. Desktop Auth Screen + PWA manifest check + Fresh Signup
    await page.setViewportSize({ width: 1440, height: 900 });
    const manifestResp = await page.request.get(`${BASE_URL}/manifest.webmanifest`);
    expect(manifestResp.status()).toBe(200);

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

    // 3. Profile tab: Genie Compass neighborhood preset + budget update + persistence across reload
    await page.getByRole("button", { name: /Profile & Safety/i }).click();
    await expect(page.getByText("Dietary & Delivery Profile")).toBeVisible();
    await page.getByRole("button", { name: "Indiranagar" }).click();
    await page.fill("#p-budget", "1000");
    await page.getByRole("button", { name: /Save Profile/i }).click();
    await expect(page.getByText(/Profile v2 saved/i)).toBeVisible({ timeout: 10000 });

    // Check Nearby Restaurants preview
    await page.getByRole("button", { name: /Nearby Restaurants/i }).click();
    await expect(page.getByText(/safe dishes/i).first()).toBeVisible({ timeout: 10000 });

    await page.reload({ waitUntil: "networkidle" });
    await expect(page.getByText("Budget ₹1000").first()).toBeVisible({ timeout: 15000 });

    // 4. Smart Combo Builder + Genie Optimizer Meal Plan Card + Atomic Apply to Cart!
    await page.getByRole("button", { name: "Complete Meal" }).click();
    await expect(page.getByRole("button", { name: /Apply Plan to Cart/i }).first()).toBeVisible({
      timeout: 15000,
    });
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "meal-plan-desktop.png"),
      fullPage: false,
    });
    await page.getByRole("button", { name: /Apply Plan to Cart/i }).first().click();
    await expect(page.getByText(/Applied \d+ item\(s\) to cart/i)).toBeVisible({ timeout: 10000 });

    // 5. Real LLM conversation (comparison table + tool trace) if LLM configured
    const healthResp = await page.request.get(`${API_URL}/health`);
    const health = await healthResp.json();
    if (health.llm_configured) {
      await page.getByRole("button", { name: /New Order Chat/i }).click();
      await page.fill(
        'input[placeholder*="Ask in English or Hinglish"]',
        "Compare two vegetarian south indian dishes under 400 in Bengaluru, no peanuts"
      );
      await page.getByRole("button", { name: "Send message" }).click();
      await expect(page.getByText(/Tool trace \(/i).first()).toBeVisible({ timeout: 45000 });
      await expect(page.getByRole("button", { name: /Add to Cart/i }).first()).toBeVisible({
        timeout: 45000,
      });
      const compareBtn = page.getByRole("button", { name: /Compare \d+ Options/i }).first();
      if (await compareBtn.isVisible()) {
        await compareBtn.click();
        await expect(page.getByText("Grounded Dish Comparison")).toBeVisible();
        await page.screenshot({
          path: path.join(SCREENSHOT_DIR, "comparison-chat-desktop.png"),
          fullPage: false,
        });
        await page.getByRole("button", { name: /Card View/i }).first().click();
      }
    }

    // Reset temp chat budget cap ("under 400") via UI button
    const resetTempBtn = page.getByRole("button", { name: /Reset temp/i });
    if (await resetTempBtn.isVisible()) {
      await resetTempBtn.click();
      await expect(page.getByText("Budget ₹1000").first()).toBeVisible({ timeout: 10000 });
    }

    // 6. Genie Express + ConfirmLock Preview + Stale Invalidation + Placement + Order Decision Receipt
    const token = await page.evaluate(() => window.sessionStorage.getItem("twiggy_genie_session_token"));
    expect(token).toBeTruthy();

    await page.request.post(`${API_URL}/api/cart/clear`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    const addResp = await page.request.post(`${API_URL}/api/cart/items`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { dish_id: "D0001", quantity: 1 },
    });
    expect(addResp.ok()).toBeTruthy();

    await page.reload({ waitUntil: "networkidle" });
    await expect(page.getByText("Mysore Masala Dosa").first()).toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: /Preview Order · ₹343/i }).click();
    const previewHeader = page.getByText("Order Preview · ConfirmLock");
    await expect(previewHeader).toBeVisible({ timeout: 10000 });
    await previewHeader.scrollIntoViewIfNeeded();
    await page.waitForTimeout(250);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "workspace-preview-desktop.png"),
      fullPage: false,
    });

    // 7. Genie Shield Modal: expand to all 8 attacks and run all 8!
    await page.getByRole("button", { name: /Genie Shield/i }).click();
    await expect(page.getByText(/Live Safety Verification/i)).toBeVisible();
    await page.getByRole("button", { name: /Show 4 Advanced Security Demos/i }).click();
    await page.getByRole("button", { name: /Run All 8/i }).click();
    await expect(page.getByText("8/8")).toBeVisible({ timeout: 25000 });
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "safety-modal-desktop.png"),
      fullPage: false,
    });
    await page.getByRole("button", { name: "Close safety modal" }).click();

    // 8. Mutate cart (+1 -> ₹686) -> verify previous preview becomes STALE & disabled, then confirm fresh preview
    await page.getByRole("button", { name: /Increase quantity of Mysore Masala Dosa/i }).click();
    await expect(page.getByText("STALE")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: /Confirm Order · ₹343/i })).toBeDisabled();

    await page.getByRole("button", { name: /Preview Order · ₹686/i }).click();
    const freshConfirm = page.getByRole("button", { name: /Confirm Order · ₹686/i });
    await expect(freshConfirm).toBeEnabled({ timeout: 10000 });
    await freshConfirm.click();

    await expect(page.getByText(/Order Placed/i).first()).toBeVisible({ timeout: 10000 });

    // Open collapsible Order Decision Receipt!
    await page.getByRole("button", { name: /Order Decision Receipt/i }).first().click();
    await expect(page.getByText("Server Budget Validation")).toBeVisible();

    // 9. Preference memory + Pause/Resume + Clear
    await page.getByRole("button", { name: /New Order Chat/i }).click();
    await expect(page.getByText("Your Usual in Bengaluru")).toBeVisible({ timeout: 10000 });

    await page.getByRole("button", { name: /Profile & Safety/i }).click();
    await page.getByRole("button", { name: /Pause Personalization/i }).click();
    await expect(page.getByText(/Personalization is currently paused/i)).toBeVisible({ timeout: 10000 });
    await page.getByRole("button", { name: /Resume Personalization/i }).click();
    await expect(page.getByText("Orders Learned")).toBeVisible({ timeout: 10000 });
    await page.getByRole("button", { name: /Clear Personalization/i }).click();
    await expect(page.getByText(/Personalization history cleared/i)).toBeVisible({ timeout: 10000 });

    // 10. Orders tab + Decision Receipt + Cancel
    await page.getByRole("button", { name: /Orders \(1\)/i }).click();
    await expect(page.getByText("Live Tracking & Orders")).toBeVisible();
    await page.getByRole("button", { name: /Order Decision Receipt/i }).first().click();
    await expect(page.getByText("Cart Snapshot & ConfirmLock")).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "orders-tracking-desktop.png"),
      fullPage: false,
    });
    await page.getByRole("button", { name: /Cancel Order/i }).first().click();
    await expect(page.getByText("CANCELLED").first()).toBeVisible({ timeout: 10000 });

    // 11. High-Value (> ₹2,000) two-step confirmation journey
    await page.getByRole("button", { name: /Genie Chat/i }).click();
    await page.getByRole("button", { name: /Adjust order budget ceiling/i }).click();
    const budgetBox = page.locator('aside input[type="number"]');
    await budgetBox.fill("4000");
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page.getByText("Budget: ₹4000").first()).toBeVisible({ timeout: 10000 });

    const hvAdd = await page.request.post(`${API_URL}/api/cart/items`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { dish_id: "D0001", quantity: 7 },
    });
    expect(hvAdd.ok()).toBeTruthy();
    await page.reload({ waitUntil: "networkidle" });

    await page.getByRole("button", { name: /Preview High-Value Order · ₹2401/i }).click();
    await expect(page.getByText(/High-Value Order Protection/i)).toBeVisible({ timeout: 10000 });
    await page.getByRole("button", { name: /Review & Approve Step 1/i }).click();
    const step2Btn = page.getByRole("button", { name: /Confirm High-Value Order \(₹2401\)/i });
    await expect(step2Btn).toBeVisible({ timeout: 10000 });
    await step2Btn.click();
    await expect(page.getByText(/Orders \(2\)/i)).toBeVisible({ timeout: 10000 });

    // 12. Genie Connect Modal: Generate Personal Token + Test Connection + Revoke
    await page.getByRole("button", { name: /Genie Connect/i }).click();
    await expect(page.getByText(/Genie Connect · Remote MCP/i)).toBeVisible();
    await page.getByRole("button", { name: "Generate Token" }).click();
    await expect(page.getByText(/Personal MCP bearer token minted/i)).toBeVisible({ timeout: 10000 });
    await page.getByRole("button", { name: /Test Connection/i }).click();
    await expect(page.getByText(/10 MCP tools · 5 UI resources/i)).toBeVisible({ timeout: 10000 });
    await page.getByRole("button", { name: /Revoke/i }).click();
    await expect(page.getByText(/MCP token revoked immediately/i)).toBeVisible({ timeout: 10000 });
    await page.getByRole("button", { name: "Close MCP modal" }).click();

    // 13. Group Dining Modal: Create Session + Revoke Invite
    await page.getByRole("button", { name: /Group Dining/i }).click();
    await expect(page.getByText(/Start a New Group Session/i)).toBeVisible();
    await page.getByRole("button", { name: "Create Group" }).click();
    await expect(page.getByText("Expiring Invite Code", { exact: true })).toBeVisible({ timeout: 10000 });
    await page.getByRole("button", { name: /Revoke/i }).click();
    await expect(page.getByText(/Invitation code revoked/i)).toBeVisible({ timeout: 10000 });
    await page.getByRole("button", { name: "Close group dining modal" }).click();

    // 14. Multi-viewport responsive checks (1024x768, 390x844, 360x800) with zero horizontal overflow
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

    // Assert ZERO console / hydration / page errors
    expect(pageErrors, `Uncaught page errors: ${pageErrors.join("; ")}`).toEqual([]);
    expect(
      consoleErrors.filter((e) => !e.includes("net::ERR_ABORTED")),
      `Browser console errors: ${consoleErrors.join("; ")}`
    ).toEqual([]);
  });
});
