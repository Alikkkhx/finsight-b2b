import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import type { components } from "@finsight/contracts";
import { expect, test, type Locator, type Page } from "@playwright/test";

const site = new URL(process.env.FINSIGHT_WEB_URL ?? "");
if (site.protocol !== "http:" || site.hostname !== "127.0.0.1" || !site.port ||
  site.href !== site.origin + "/") {
  throw new Error("Auth UI verification requires the owned loopback site");
}
test.use({ baseURL: site.origin });

type Credentials = components["schemas"]["LoginRequest"];
type AuthFixture = Credentials & { organization_id: string; branch_id: string };

function readFixture(): AuthFixture {
  const path = process.env.FINSIGHT_AUTH_FIXTURE;
  if (!path) throw new Error("Owned synthetic fixture required");
  return JSON.parse(readFileSync(path, "utf8"));
}

async function submitLogin(target: Page, { organization_slug, email, password }: Credentials) {
  // Keep synthetic credential values out of Playwright action logs.
  await target.evaluate(({ organization_slug, email, password }) => {
    const input = (id: string) => document.getElementById(id) as HTMLInputElement;
    input("organization").value = organization_slug;
    input("email").value = email;
    input("password").value = password;
  }, { organization_slug, email, password });
  await target.getByRole("button", { name: "Войти", exact: true }).click();
}

const staffRoute = "/workspace/staff";
const analystRole = "Банковский аналитик";
const fixtureBranch = "17 · Synthetic auth acceptance branch";

async function setSyntheticCredential(input: Locator, value: string) {
  await input.evaluate((element, credential) => {
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set;
    if (!(element instanceof HTMLInputElement) || !setValue) throw new Error("Expected credential input");
    setValue.call(element, credential);
    element.dispatchEvent(new Event("input", { bubbles: true }));
  }, value);
}

class StaffScreen {
  constructor(private readonly page: Page) {}

  get entry() { return this.page.getByRole("link", { name: "Сотрудники", exact: true }); }
  get heading() { return this.page.getByRole("heading", { name: "Сотрудники", level: 1 }); }
  get list() { return this.page.getByRole("list", { name: "Список сотрудников" }); }
  get add() { return this.page.getByRole("button", { name: "Добавить сотрудника", exact: true }); }
  get analyst() {
    return this.list.getByRole("listitem").filter({
      has: this.page.getByText(analystRole, { exact: true }),
    });
  }

  dialog(name: string) { return this.page.getByRole("dialog", { name, exact: true }); }

  async openAnalystEditor() {
    await this.analyst.getByRole("button", { name: /^Изменить доступ для / }).click();
    return this.dialog("Изменить доступ");
  }

  mutation(method: "POST" | "PUT", suffix = "") {
    return this.page.waitForResponse(response =>
      response.url() === site.origin + "/api/v1/users" + suffix
      && response.request().method() === method,
    );
  }
}

async function staffIdentity(page: Page) {
  return page.evaluate(async () => {
    const response = await fetch("/api/v1/auth/me", { cache: "no-store", redirect: "error" });
    const identity: components["schemas"]["IdentityResponse"] | null =
      response.ok ? await response.json() : null;
    return { status: response.status, identity };
  });
}

test("real site login, cross-tab refresh, revocation and logout", async ({ page, context }) => {
  const fixture = readFixture();
  const role = "Администратор организации";
  await page.goto("/workspace");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Вход в FinSight AI" })).toBeVisible();
  await page.setViewportSize({ width: 375, height: 812 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  expect(axe.violations).toEqual([]);
  await submitLogin(page, { ...fixture, password: "incorrect synthetic password" });
  await expect(page.getByRole("main").getByRole("alert")).toHaveText("Проверьте код организации, email и пароль");
  await submitLogin(page, fixture);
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
  await submitLogin(page, fixture);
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

test("staff screen creates, changes and blocks a real analyst", async ({ page, context, browser }) => {
  const fixture = readFixture();
  const staff = new StaffScreen(page);
  await page.goto(staffRoute);
  await expect(page).toHaveURL(/\/login$/);
  await submitLogin(page, fixture);
  await expect(page).toHaveURL(/\/workspace$/);
  await expect(page.getByText("Администратор организации", { exact: true })).toBeVisible();
  await staff.entry.click();
  await expect(page).toHaveURL(/\/workspace\/staff$/);
  await expect(staff.heading).toBeVisible();
  await expect(staff.list).toBeVisible();

  await page.setViewportSize({ width: 375, height: 812 });
  await expect(staff.add).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  expect(axe.violations).toEqual([]);

  const analyst = {
    organization_slug: fixture.organization_slug,
    email: `analyst-${randomBytes(8).toString("hex")}@example.com`,
    password: randomBytes(32).toString("base64url"),
  };
  await staff.add.click();
  const create = staff.dialog("Добавить сотрудника");
  await expect(create).toBeVisible();
  await setSyntheticCredential(create.getByLabel("Рабочий email", { exact: true }), analyst.email);
  await setSyntheticCredential(create.getByLabel("Начальный пароль", { exact: true }), analyst.password);
  await create.getByRole("checkbox", { name: analystRole, exact: true }).check();
  await create.getByRole("checkbox", { name: fixtureBranch, exact: true }).check();
  const [createdResponse] = await Promise.all([
    staff.mutation("POST"),
    create.getByRole("button", { name: "Создать сотрудника", exact: true }).click(),
  ]);
  expect(createdResponse.status()).toBe(201);
  const created: components["schemas"]["StaffMemberResponse"] = await createdResponse.json();
  expect(created.assignment.branch_ids).toEqual([fixture.branch_id]);
  await expect(create).toBeHidden();
  await expect(staff.analyst.getByText(fixtureBranch, { exact: true })).toBeVisible();

  const analystContext = await browser.newContext({ baseURL: site.origin });
  try {
    const analystPage = await analystContext.newPage();
    const analystStaff = new StaffScreen(analystPage);
    await analystPage.goto("/login");
    await submitLogin(analystPage, analyst);
    await expect(analystPage).toHaveURL(/\/workspace$/);
    await expect(analystPage.getByText(analystRole, { exact: true })).toBeVisible();
    await expect(analystStaff.entry).toHaveCount(0);
    expect(await staffIdentity(analystPage)).toMatchObject({
      status: 200,
      identity: {
        organization_id: fixture.organization_id,
        user_id: created.id,
        roles: ["bank_analyst"],
        branch_ids: [fixture.branch_id],
      },
    });
    await analystPage.goto(staffRoute);
    await expect(analystPage.getByRole("heading", { name: "Доступ ограничен" })).toBeVisible();
    await expect(analystPage.getByRole("main").getByRole("alert"))
      .toHaveText("Управлять сотрудниками может администратор организации");
    await expect(analystStaff.list).toHaveCount(0);
    await expect(analystStaff.add).toHaveCount(0);

    // Both tabs open the same version. Only the first save can change the assignment.
    const stalePage = await context.newPage();
    try {
      await stalePage.goto(staffRoute);
      const stale = new StaffScreen(stalePage);
      const staleEditor = await stale.openAnalystEditor();
      await staleEditor.getByRole("checkbox", { name: "Наблюдатель", exact: true }).check();
      const editor = await staff.openAnalystEditor();
      const branch = editor.getByRole("checkbox", { name: fixtureBranch, exact: true });
      await expect(branch).toBeChecked();
      await branch.uncheck();
      const editPath = `/${created.id}/access`;
      const [updated] = await Promise.all([
        staff.mutation("PUT", editPath),
        editor.getByRole("button", { name: "Сохранить изменения", exact: true }).click(),
      ]);
      expect(updated.status()).toBe(200);
      await expect(editor).toBeHidden();
      await expect(staff.analyst.getByText("Филиалы не назначены", { exact: true })).toBeVisible();
      const [conflict] = await Promise.all([
        stale.mutation("PUT", editPath),
        staleEditor.getByRole("button", { name: "Сохранить изменения", exact: true }).click(),
      ]);
      expect(conflict.status()).toBe(409);
      await expect(stalePage.getByText("Данные сотрудника изменились. Обновите список и откройте форму снова", { exact: true }))
        .toBeVisible();
      await expect(staleEditor.getByRole("button", { name: "Сохранить изменения", exact: true })).toBeDisabled();
      await stalePage.getByRole("button", { name: "Обновить список", exact: true }).click();
      await expect(staleEditor).toBeHidden();
      await expect(stale.analyst.getByText("Филиалы не назначены", { exact: true })).toBeVisible();
    } finally {
      await stalePage.close();
    }

    expect((await staffIdentity(analystPage)).status).toBe(401);
    await analystPage.goto("/login");
    await submitLogin(analystPage, analyst);
    await expect(analystPage.getByText(analystRole, { exact: true })).toBeVisible();
    expect(await staffIdentity(analystPage)).toMatchObject({
      status: 200, identity: { roles: ["bank_analyst"], branch_ids: [] },
    });

    await staff.analyst.getByRole("button", { name: /^Заблокировать / }).click();
    const confirmation = staff.dialog("Заблокировать сотрудника");
    await expect(confirmation).toBeVisible();
    expect((await staffIdentity(analystPage)).status).toBe(200);
    const [blocked] = await Promise.all([
      staff.mutation("POST", `/${created.id}/deactivate`),
      confirmation.getByRole("button", { name: "Подтвердить блокировку", exact: true }).click(),
    ]);
    expect(blocked.status()).toBe(200);
    await expect(confirmation).toBeHidden();
    await expect(staff.analyst.getByText("Заблокирован", { exact: true })).toBeVisible();
    expect((await staffIdentity(analystPage)).status).toBe(401);
    await analystPage.goto("/workspace");
    await expect(analystPage).toHaveURL(/\/login$/);
  } finally {
    await analystContext.close();
  }
});

test("staff list stays hidden while a cross-tab session change is rechecked", async ({ page, context }) => {
  const staff = new StaffScreen(page);
  await page.goto("/login");
  await submitLogin(page, readFixture());
  await Promise.all([
    page.waitForResponse(response => new URL(response.url()).pathname === "/api/v1/branches" && response.ok()),
    staff.entry.click(),
  ]);
  await expect(staff.list).toBeVisible();

  const holdRead = () => ({ status: null as number | null, release: Promise.withResolvers<void>() });
  const stale = holdRead();
  const fresh = holdRead();
  const reads = [stale, fresh];
  let next = 0;
  const broadcaster = await context.newPage();
  try {
    await broadcaster.goto("/health/live");
    await page.route("**/api/v1/auth/me", async route => {
      const held = reads[next++];
      if (!held) {
        await route.continue();
        return;
      }
      try {
        const response = await route.fetch({ timeout: 3_000 });
        held.status = response.status();
        await held.release.promise;
        await route.fulfill({ response });
      } catch {
        held.status = 0;
        await route.abort().catch(() => {});
      }
    });
    await page.bringToFront();
    await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent("pageshow")));
    await expect.poll(() => stale.status, { timeout: 4_000 }).toBe(200);
    await broadcaster.evaluate(() => {
      const channel = new BroadcastChannel("finsight-session");
      channel.postMessage("changed");
      channel.close();
    });
    await expect(staff.list).toBeHidden();
    await expect(staff.add).toBeHidden();

    stale.release.resolve();
    await expect.poll(() => fresh.status, { timeout: 4_000 }).toBe(200);
    await expect(staff.list).toBeHidden();
    await expect(staff.add).toBeHidden();

    fresh.release.resolve();
    await expect(staff.list).toBeVisible();
  } finally {
    for (const held of reads) held.release.resolve();
    await page.unrouteAll({ behavior: "wait" });
    await broadcaster.close();
  }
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
