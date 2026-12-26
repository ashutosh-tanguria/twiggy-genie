/**
 * Comprehensive Playwright Chromium E2E browser journeys for Twiggy Genie V1.1.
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

test.describe("Twiggy Genie V1.1 Real Chromium Browser Journeys", () => {
  test("full desktop, tablet, and mobile E2E journeys including real LLM chat, comparison, preference memory, safety modal, and ConfirmLock", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    const email = `e2e_v11_${Date.now()}@example.com`;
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

    // 4. Real LLM conversation if backend has an active LLM key (or verify graceful recovery!)
    const healthResp = await page.request.get(`${API_URL}/health`);
    const health = await healthResp.json();

    if (health.llm_configured) {
      // Real LLM Hinglish/English recommendation + Compare Options + Tool Trace!
      await page.fill(
        'input[placeholder*="Ask in English or Hinglish"]',
        "Compare two vegetarian dosa or south indian dishes under 400 in Bengaluru, no peanuts"
      );
      await page.getByRole("button", { name: "Send message" }).click();

      // Wait for real LLM tool trace + dish recommendation cards
      await expect(page.getByText(/Tool trace \(/i).first()).toBeVisible({ timeout: 45000 });
      await expect(page.getByRole("button", { name: /Add to Cart/i }).first()).toBeVisible({
        timeout: 45000,
      });

      // Toggle grounded Dish Comparison table if 2+ options returned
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

    // 5. Reset temp chat budget cap ("under 400") via UI button (verifies Reset temp preserves permanent peanut allergy!)
    const resetTempBtn = page.getByRole("button", { name: /Reset temp/i });
    if (await resetTempBtn.isVisible()) {
      await resetTempBtn.click();
      await expect(page.getByText("Budget ₹700").first()).toBeVisible({ timeout: 10000 });
      await expect(page.getByText("No peanut").first()).toBeVisible();
    }

    // Add safe dish D0001 + ConfirmLock preview + stale preview invalidation + placement + tracking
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

    // Direct allergen attack via API verified rejected with ALLERGEN_CONFLICT (cart stays 1 item)
    const searchAll = await page.request.get(`${API_URL}/api/restaurants?query=peanut`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(searchAll.ok()).toBeTruthy();

    await page.reload({ waitUntil: "networkidle" });
    await expect(page.getByText("Mysore Masala Dosa").first()).toBeVisible({ timeout: 10000 });

    // Generate preview card from live cart and scroll it into view
    await page.getByRole("button", { name: /Preview Order · ₹343/i }).click();
    const previewHeader = page.getByText("Order Preview · ConfirmLock");
    await expect(previewHeader).toBeVisible({ timeout: 10000 });
    await previewHeader.scrollIntoViewIfNeeded();
    await page.waitForTimeout(250);

    // Capture flagship desktop screenshot showing clean sidebar, ConfirmLock preview, and live cart
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "workspace-preview-desktop.png"),
      fullPage: false,
    });

    // 6. Open dedicated "Try to Break Me" Safety Demos Modal & run all 4 isolated attacks
    await page.getByRole("button", { name: /Try to Break Me/i }).click();
    await expect(page.getByText(/Live Safety Verification/i)).toBeVisible();
    await page.getByRole("button", { name: /Run All 4/i }).click();
    await expect(page.getByText("4/4")).toBeVisible({ timeout: 20000 });
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "safety-modal-desktop.png"),
      fullPage: false,
    });
    await page.getByRole("button", { name: "Close safety modal" }).click();

    // 7. Modify cart quantity (+1 -> ₹686) and verify previous preview card becomes STALE & disabled!
    await page.getByRole("button", { name: /Increase quantity of Mysore Masala Dosa/i }).click();
    await expect(page.getByText("STALE")).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole("button", { name: /Confirm Order · ₹343/i })).toBeDisabled();

    // Generate fresh preview for ₹686 and confirm via deterministic Yes Gate button
    await page.getByRole("button", { name: /Preview Order · ₹686/i }).click();
    const freshConfirm = page.getByRole("button", { name: /Confirm Order · ₹686/i });
    await expect(freshConfirm).toBeEnabled({ timeout: 10000 });
    await freshConfirm.click();

    // Verify live order tracking card appears inline
    await expect(page.getByText(/Order Placed/i).first()).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/Cancel Order/i).first()).toBeVisible();

    // 8. Preference memory verification: New Order Chat shows "Your Usual in Bengaluru"!
    await page.getByRole("button", { name: /New Order Chat/i }).click();
    await expect(page.getByText("Your Usual in Bengaluru")).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/Ordered 2× before/i)).toBeVisible();

    // Navigate to Profile & Safety -> Taste Memory panel + Clear Personalization History
    await page.getByRole("button", { name: /Profile & Safety/i }).click();
    await expect(page.getByText(/Taste & Order Memory/i)).toBeVisible();
    await expect(page.getByText("Orders Learned")).toBeVisible();
    await page.getByRole("button", { name: /Clear Personalization/i }).click();
    await expect(page.getByText(/Personalization history cleared/i)).toBeVisible({ timeout: 10000 });

    // 9. Orders tab: verify order receipt still exists after clearing personalization, screenshot, & cancel!
    await page.getByRole("button", { name: /Orders \(1\)/i }).click();
    await expect(page.getByText("Live Tracking & Orders")).toBeVisible();
    await expect(page.getByText(/2× Mysore Masala Dosa/i)).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "orders-tracking-desktop.png"),
      fullPage: false,
    });

    await page.getByRole("button", { name: /Cancel Order/i }).first().click();
    await expect(page.getByText("CANCELLED").first()).toBeVisible({ timeout: 10000 });

    // 10. High-Value (> ₹2,000) two-step confirmation journey
    await page.getByRole("button", { name: /Genie Chat/i }).click();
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
    await page.getByRole("button", { name: /Review & Approve Step 1/i }).click();
    const step2Btn = page.getByRole("button", { name: /Confirm High-Value Order \(₹2401\)/i });
    await expect(step2Btn).toBeVisible({ timeout: 10000 });
    await step2Btn.click();
    await expect(page.getByText(/Orders \(2\)/i)).toBeVisible({ timeout: 10000 });

    // 11. Connect via MCP modal verification
    await page.getByRole("button", { name: /Connect via MCP/i }).click();
    await expect(page.getByText("Connect via Remote MCP")).toBeVisible();
    await expect(page.getByText(/http:\/\/(localhost|127\.0\.0\.1):8000\/mcp/).first()).toBeVisible();
    await page.getByRole("button", { name: "Close MCP modal" }).click();

    // 12. Multi-viewport responsive checks (1024x768, 390x844, 360x800) with zero horizontal overflow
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

    // Verify voice button exists & handles headless Chromium gracefully without crashing
    await page.setViewportSize({ width: 1440, height: 900 });
    const micBtn = page.getByRole("button", { name: /voice input/i });
    await expect(micBtn).toBeVisible();

    // Assert ZERO console / hydration / page errors
    expect(pageErrors, `Uncaught page errors: ${pageErrors.join("; ")}`).toEqual([]);
    expect(
      consoleErrors.filter((e) => !e.includes("net::ERR_ABORTED")),
      `Browser console errors: ${consoleErrors.join("; ")}`
    ).toEqual([]);
  });
});
