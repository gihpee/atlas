import { readFileSync } from "node:fs";
import { type Browser, expect, type Page, test } from "@playwright/test";

// Открытый сервис (DESIGN.md, раздел 14): регистрация, проект, ключ, приглашение и изоляция проектов.
const owner = () => JSON.parse(readFileSync(new URL("./.owner", import.meta.url), "utf8"));
// MCP не проходит через Vite: запросы идут прямо в сервис из e2e_serve.
const MCP = "http://127.0.0.1:8765/mcp";

async function register(page: Page, name: string, password: string) {
  await page.getByLabel("Имя").fill(name);
  await page.getByLabel("Пароль").fill(password);
  await page.getByRole("button", { name: "Зарегистрироваться" }).click();
}

async function signedIn(browser: Browser, name: string, password: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await page.goto("/#/login");
  await page.getByLabel("Имя").fill(name);
  await page.getByLabel("Пароль").fill(password);
  await page.getByRole("button", { name: "Войти" }).click();
  await expect(page.getByRole("link", { name: name })).toBeVisible();
  return page;
}

test("новый человек регистрируется, заводит проект и ключ, чужой проект ему не виден", async ({ page, request }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Регистрация" }).first().click();
  await register(page, "anna", "anna long password");

  await expect(page.getByRole("heading", { name: "Первый проект" })).toBeVisible();
  await page.getByLabel("Ключ").fill("atl");
  await page.getByLabel("Название").fill("Атлас Анны");
  await page.getByRole("button", { name: "Завести проект" }).click();
  await expect(page.getByRole("heading", { name: "Настройки проекта" })).toBeVisible();
  await expect(page.getByText("ATL «Атлас Анны», вы — владелец.")).toBeVisible();

  await page.getByRole("link", { name: "Доска" }).click();
  await expect(page.getByText("Топологии движков")).toHaveCount(0);
  await page.goto("/#/LF");
  await expect(page.getByText("Проекта LF нет.")).toBeVisible();
  await expect(page.getByText("Топологии движков")).toHaveCount(0);

  await page.goto("/#/account");
  await page.getByLabel("Имя ключа").fill("ноутбук");
  await page.getByRole("button", { name: "Выпустить ключ" }).click();
  const secret = (await page.getByText(/^atlas_/).textContent())!.trim();
  const mcp = { headers: { Authorization: `Bearer ${secret}`, Accept: "application/json, text/event-stream" }, data: {} };
  expect((await request.post(MCP, mcp)).status()).not.toBe(401);

  await page.getByRole("button", { name: "Ключ сохранён" }).click();
  await expect(page.getByText(secret)).toHaveCount(0);
  const row = page.getByRole("listitem").filter({ hasText: "ноутбук" });
  await row.getByRole("button", { name: "Отозвать" }).click();
  await row.getByRole("button", { name: "Точно отозвать" }).click();
  await expect(page.getByText("Действующих ключей нет.")).toBeVisible();
  expect((await request.post(MCP, mcp)).status()).toBe(401);
});

test("владелец зовёт участника ссылкой и убирает его", async ({ browser }) => {
  const { name, password } = owner();
  const host = await signedIn(browser, name, password);
  await host.goto("/#/LF/settings");
  await host.getByRole("button", { name: "Создать ссылку" }).click();
  const link = (await host.getByText(/#\/invite\/inv_/).textContent())!.trim();

  const guest = await (await browser.newContext()).newPage();
  await guest.goto(link);
  await expect(guest.getByText("owner зовёт в проект LF «Looma Float», роль — участник.")).toBeVisible();
  await register(guest, "boris", "boris long password");
  await expect(guest.getByRole("region", { name: "Принята" }).getByText("Топологии движков")).toBeVisible();

  // Участник читает решения, но не отвечает на них.
  await guest.getByRole("link", { name: "Решения" }).click();
  await expect(guest.getByRole("heading", { name: "Ждут ответа" })).toBeVisible();
  await expect(guest.getByText("Решение фиксирует владелец проекта.").or(guest.getByText("Предложенных решений нет."))).toBeVisible();
  await expect(guest.getByRole("button", { name: "Принять" })).toHaveCount(0);
  await guest.getByRole("link", { name: "Настройки" }).click();
  await expect(guest.getByText("LF «Looma Float», вы — участник.")).toBeVisible();
  await expect(guest.getByRole("button", { name: "Создать ссылку" })).toHaveCount(0);

  await host.reload();
  const member = host.getByRole("listitem").filter({ hasText: "boris" });
  await expect(member).toContainText("участник");
  await member.getByRole("button", { name: "Убрать" }).click();
  await member.getByRole("button", { name: "Точно убрать" }).click();
  await expect(host.getByRole("listitem").filter({ hasText: "boris" })).toHaveCount(0);

  await guest.goto("/#/LF");
  await expect(guest.getByText("Проекта LF нет.")).toBeVisible();
});
