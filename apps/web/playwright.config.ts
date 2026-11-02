import { defineConfig, devices } from "@playwright/test";

const target = process.env.FINSIGHT_WEB_URL;
if (!target) throw new Error("Set FINSIGHT_WEB_URL to an owned local production server");
const url = new URL(target);
const channel = process.env.FINSIGHT_BROWSER_CHANNEL ?? "chromium";
if (!["chromium", "chrome", "msedge"].includes(channel)) throw new Error("Unsupported browser channel");
if (url.protocol !== "http:" || !["127.0.0.1", "[::1]"].includes(url.hostname)
  || url.username || url.password || url.pathname !== "/" || url.search || url.hash) {
  throw new Error("Browser smoke is restricted to a loopback HTTP origin");
}
export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: true,
  timeout: 30_000,
  reporter: "list",
  use: { ...devices["Desktop Chrome"], channel, baseURL: url.origin, trace: "retain-on-failure" },
});
