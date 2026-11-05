import { defineConfig, devices } from "@playwright/test";

const target = process.env.FINSIGHT_AUTH_URL;
if (!target) throw new Error("Use the owned verify_auth_browser.py driver");
const url = new URL(target);
const channel = process.env.FINSIGHT_BROWSER_CHANNEL ?? "chromium";
if (!["chromium", "chrome", "msedge"].includes(channel)
  || url.protocol !== "http:" || url.hostname !== "127.0.0.1" || !url.port
  || url.username || url.password || url.pathname !== "/" || url.search || url.hash) {
  throw new Error("Auth acceptance requires an owned loopback HTTP API");
}
export default defineConfig({
  testDir: "./tests/auth-e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: true,
  timeout: 30_000,
  reporter: "list",
  use: {
    ...devices["Desktop Chrome"], channel, baseURL: url.origin,
    trace: "off", video: "off", screenshot: "off",
  },
});
