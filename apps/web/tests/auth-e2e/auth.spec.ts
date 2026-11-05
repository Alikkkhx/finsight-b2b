import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

test("real browser cookie and CSRF lifecycle", async ({ page, context }) => {
  const path = process.env.FINSIGHT_AUTH_FIXTURE;
  if (!path) throw new Error("Owned synthetic fixture required");
  const fixture: { organization_slug: string; email: string; password: string } =
    JSON.parse(readFileSync(path, "utf8"));
  await page.goto("/health/live");
  const result = await page.evaluate(async (data) => {
    const base = "/api/v1/auth/";
    const get = (name: string) => fetch(base + name, { credentials: "same-origin" });
    const csrf = async () => (await (await get("csrf")).json() as { csrf_token: string }).csrf_token;
    const post = (name: string, token: string, body?: object) => fetch(base + name, {
      method: "POST", credentials: "same-origin",
      headers: { "X-CSRF-Token": token, ...(body ? { "Content-Type": "application/json" } : {}) },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    const anonymous = (await get("me")).status;
    const token = await csrf();
    const badCsrf = (await post("login", "forged", data)).status;
    const login = await post("login", token, data);
    const noCredentialsInJson = JSON.stringify(await login.json()) === '{"status":"authenticated"}';
    const visibleCookies = document.cookie.split(";").map((c) => c.trim().split("=")[0]);
    const identity = (await get("me")).status;
    const refresh = (await post("refresh", await csrf())).status;
    return {
      anonymous, badCsrf, login: login.status, identity, refresh,
      noCredentialsInJson, onlyCsrfVisible: visibleCookies.length === 1
        && visibleCookies[0] === "finsight_csrf",
    };
  }, { organization_slug: fixture.organization_slug, email: fixture.email, password: fixture.password });
  expect(result).toEqual({
    anonymous: 401, badCsrf: 403, login: 200, identity: 200, refresh: 200,
    noCredentialsInJson: true, onlyCsrfVisible: true,
  });
  const cookies = await context.cookies();
  expect(cookies.length === 3 && cookies.every((cookie) => cookie.path === "/"
    && cookie.domain === "127.0.0.1" && cookie.sameSite === "Lax"
    && !cookie.secure && cookie.httpOnly === (cookie.name !== "finsight_csrf"))).toBe(true);
  const api = process.env.FINSIGHT_AUTH_URL;
  const web = process.env.FINSIGHT_WEB_URL;
  if (!api || !web || new URL(web).hostname !== "127.0.0.1") throw new Error("Owned targets required");
  await page.goto(web);
  const crossOrigin = page.waitForResponse((response) => response.url() === api + "/api/v1/auth/logout");
  await page.evaluate((action) => {
    const form = document.createElement("form");
    form.method = "POST";
    form.action = action;
    document.body.appendChild(form);
    form.submit();
  }, api + "/api/v1/auth/logout");
  expect((await crossOrigin).status()).toBe(403);
  await page.waitForURL(api + "/api/v1/auth/logout");
  await page.goto(api + "/health/live");
  const ending = await page.evaluate(async () => {
    const identity = (await fetch("/api/v1/auth/me")).status;
    const token = await (await fetch("/api/v1/auth/csrf")).json() as { csrf_token: string };
    const logout = (await fetch("/api/v1/auth/logout", {
      method: "POST", headers: { "X-CSRF-Token": token.csrf_token },
    })).status;
    return { identity, logout, afterLogout: (await fetch("/api/v1/auth/me")).status };
  });
  expect(ending).toEqual({ identity: 200, logout: 200, afterLogout: 401 });
  expect((await context.cookies()).length).toBe(0);
});
