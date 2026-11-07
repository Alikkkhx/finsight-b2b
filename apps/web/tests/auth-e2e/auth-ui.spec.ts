import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const site = new URL(process.env.FINSIGHT_WEB_URL ?? "");
if (site.protocol !== "http:" || site.hostname !== "127.0.0.1" || !site.port ||
  site.href !== site.origin + "/") {
  throw new Error("Auth UI verification requires the owned loopback site");
}
test.use({ baseURL: site.origin });

test("real site login, cross-tab refresh, revocation and logout", async ({ page, context }) => {
  const path = process.env.FINSIGHT_AUTH_FIXTURE;
  if (!path) throw new Error("Owned synthetic fixture required");
  const fixture: { organization_slug: string; email: string; password: string; organization_id: string } =
    JSON.parse(readFileSync(path, "utf8"));

  async function submitLogin(target: Page, password: string) {
    // Keep synthetic credential values out of Playwright action logs.
    await target.evaluate(({ org, email, password }) => {
      const input = (id: string) => document.getElementById(id) as HTMLInputElement;
      input("organization").value = org;
      input("email").value = email;
      input("password").value = password;
    }, { org: fixture.organization_slug, email: fixture.email, password });
    await target.getByRole("button", { name: "Войти", exact: true }).click();
  }

  const role = "Администратор организации";
  await page.goto("/workspace");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Вход в FinSight AI" })).toBeVisible();
  await page.setViewportSize({ width: 375, height: 812 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  expect(axe.violations).toEqual([]);
  await submitLogin(page, "incorrect synthetic password");
  await expect(page.getByRole("main").getByRole("alert")).toHaveText("Проверьте код организации, email и пароль");
  await submitLogin(page, fixture.password);
  await expect(page).toHaveURL(/\/workspace$/);
  await expect(page.getByText(role, { exact: true })).toBeVisible();
  await expect(page.getByText(fixture.organization_id, { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText(role, { exact: true })).toBeVisible();

  const before = await context.cookies();
  const refresh = before.find(cookie => cookie.name === "finsight_refresh");
  const csrf = before.find(cookie => cookie.name === "finsight_csrf");
  expect(Boolean(refresh?.httpOnly && csrf && !csrf.httpOnly)).toBe(true);
  const denied = await page.evaluate(async () => (await fetch("/api/v1/auth/logout", { method: "POST" })).status);
  expect(denied).toBe(403);

  // Expire only access to exercise the real single-use refresh path in two tabs.
  const other = await context.newPage();
  await context.clearCookies({ name: "finsight_access" });
  let rotations = 0;
  context.on("request", request => {
    if (request.method() === "POST" && request.url() === site.origin + "/api/v1/auth/refresh") rotations += 1;
  });
  await Promise.all([page.goto("/workspace"), other.goto("/workspace")]);
  await expect(page.getByText(role, { exact: true })).toBeVisible();
  await expect(other.getByText(role, { exact: true })).toBeVisible();
  expect(rotations).toBe(1);

  // Replay from Node without changing the browser cookie jar or logging request headers.
  const replay = await fetch(site.origin + "/api/v1/auth/refresh", {
    method: "POST",
    redirect: "error",
    signal: AbortSignal.timeout(5_000),
    headers: {
      Origin: site.origin,
      Cookie: `finsight_refresh=${refresh!.value}; finsight_csrf=${csrf!.value}`,
      "X-CSRF-Token": csrf!.value,
    },
  });
  expect(replay.status).toBe(401);
  await page.reload();
  await expect(page).toHaveURL(/\/login$/);
  await other.close();
  await submitLogin(page, fixture.password);
  await expect(page.getByText(role, { exact: true })).toBeVisible();
  const secondTab = await context.newPage();
  await secondTab.goto("/workspace");
  await expect(secondTab.getByText(role, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Выйти", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(secondTab).toHaveURL(/\/login$/);
  await page.goto("/workspace");
  await expect(page).toHaveURL(/\/login$/);
});

test("workspace stops waiting for a stalled session read", async ({ page }) => {
  const stalled = Promise.withResolvers<void>();
  await page.route("**/api/v1/auth/me", async route => {
    await stalled.promise;
    await route.abort().catch(() => {});
  });
  try {
    await Promise.all([page.waitForRequest("**/api/v1/auth/me"), page.goto("/workspace")]);
    await expect(page.getByRole("main").getByRole("alert"))
      .toHaveText("Сервис входа недоступен. Попробуйте ещё раз", { timeout: 7_000 });
    await expect(page).toHaveURL(/\/workspace$/);
  } finally {
    stalled.resolve();
  }
});
