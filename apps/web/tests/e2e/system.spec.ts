import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const state = process.env.FINSIGHT_SMOKE_STATE;
if (!["up", "db-down", "redis-down", "s3-down", "api-down"].includes(state ?? "")) throw new Error("Set an explicit supported FINSIGHT_SMOKE_STATE");
const titles = { up: "Связь установлена", "db-down": "Часть сервисов недоступна", "redis-down": "Часть сервисов недоступна", "s3-down": "Часть сервисов недоступна", "api-down": "Нет связи с сервисом" };
const expected = titles[state as keyof typeof titles];

test("real service state, refresh, keyboard, accessibility and local-only browser requests", async ({ page }) => {
  const errors: string[] = [];
  const external: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", request => { if (new URL(request.url()).origin !== new URL(process.env.FINSIGHT_WEB_URL!).origin) external.push(request.url()); });
  const response = await page.goto("/");
  expect(response?.status()).toBe(200);
  expect(response?.headers()["x-content-type-options"]).toBe("nosniff");
  expect(response?.headers()["x-frame-options"]).toBe("DENY");
  expect(response?.headers()["x-powered-by"]).toBeUndefined();
  expect(await response!.text()).not.toContain("http://api:8000");
  await expect(page.getByRole("heading", { level: 1, name: "Состояние системы" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: expected })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "ru");
  const checked = page.locator("time");
  const initial = await checked.getAttribute("datetime");
  // Delay the real refresh request to observe pending feedback; never mock its data.
  await page.route("**/*", async route => {
    if (route.request().headers()["rsc"] === "1") await new Promise(resolve => setTimeout(resolve, 750));
    await route.continue();
  });
  await page.getByRole("button", { name: "Проверить снова" }).click();
  await expect(page.getByRole("button", { name: "Проверяем соединение…" })).toBeDisabled();
  await expect(checked).not.toHaveAttribute("datetime", initial!);
  await expect(page.getByRole("heading", { level: 2, name: expected })).toBeVisible();
  const failed = { "db-down": "postgresql", "redis-down": "redis", "s3-down": "s3" };
  for (const service of ["postgresql", "redis", "s3"]) {
    const expectedState = state === "api-down" ? "unreachable"
      : state !== "up" && failed[state as keyof typeof failed] === service ? "dependency-down" : "up";
    await expect(page.locator(`[data-service="${service}"]`)).toHaveAttribute("data-state", expectedState);
  }
  if (state !== "up" && state !== "api-down") await expect(page.locator(".request-reference code")).toHaveText(/^[0-9a-f-]{36}$/);
  await page.reload();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Перейти к содержимому" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
  const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  expect(axe.violations).toEqual([]);
  expect(errors).toEqual([]);
  expect(external).toEqual([]);
});
test("375px and 200% text remain readable without horizontal overflow", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: expected, level: 2 })).toBeVisible();
  await expect(page.getByRole("button", { name: "Проверить снова" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.evaluate(() => {
    const elements = [...document.querySelectorAll<HTMLElement>("h1,h2,h3,p,a,button,span")];
    const sizes = elements.map(element => parseFloat(getComputedStyle(element).fontSize));
    elements.forEach((element, index) => { element.style.fontSize = `${sizes[index]! * 2}px`; });
  });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
test("unknown pages return a usable 404", async ({ page }) => {
  const response = await page.goto("/missing-page");
  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Страница не найдена" })).toBeVisible();
  await page.getByRole("link", { name: "На главную", exact: true }).click();
  await expect(page.getByRole("heading", { name: expected, level: 2 })).toBeVisible();
});

if (state === "api-down") {
  test("workspace reports a real authentication API outage", async ({ page }) => {
    const attempted = page.waitForRequest("**/api/v1/auth/me");
    await page.goto("/workspace");
    await attempted;
    await expect(page.getByRole("main").getByRole("alert"))
      .toHaveText("Сервис входа недоступен. Попробуйте ещё раз", { timeout: 7_000 });
    await expect(page.getByRole("button", { name: "Проверить доступ снова" })).toBeVisible();
    await expect(page).toHaveURL(/\/workspace$/);
  });
}
