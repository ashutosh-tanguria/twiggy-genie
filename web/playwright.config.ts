import { defineConfig } from "@playwright/test";
import fs from "fs";
import os from "os";
import path from "path";

const cachedChromium =
  process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ||
  path.join(os.homedir(), ".cache", "ms-playwright", "chromium-1255", "chrome-linux64", "chrome");
const launchExecutable = fs.existsSync(cachedChromium) ? cachedChromium : undefined;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60000,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.BASE_URL || "http://127.0.0.1:3000",
    headless: true,
    launchOptions: launchExecutable ? { executablePath: launchExecutable } : undefined,
    trace: "off",
  },
});
