import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

// Владелец проходит цикл задачи, засеянный e2e_serve, и фиксирует решение по вопросу исполнителя.
test("владелец прослеживает цикл задачи и фиксирует решение", async ({ page }) => {
  const owner = JSON.parse(readFileSync(new URL("./.owner", import.meta.url), "utf8"));

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Карта проекта, которую ведут агенты" })).toBeVisible();
  await page.getByRole("button", { name: "Войти" }).or(page.getByRole("link", { name: "Войти" })).first().click();
  await page.getByLabel("Имя").fill(owner.name);
  await page.getByLabel("Пароль").fill(owner.password);
  await page.getByRole("button", { name: "Войти" }).click();

  const accepted = page.getByRole("region", { name: "Принята" });
  await expect(accepted.getByText("Топологии движков")).toBeVisible();
  await accepted.getByText("Топологии движков").click();

  await expect(page.getByRole("heading", { name: "LF-1 Топологии движков" })).toBeVisible();
  await expect(page.locator("strong", { hasText: "нескольких" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Круг 1" })).toBeVisible();
  await expect(page.getByText("Нет проверки пустой топологии.")).toBeVisible();
  await expect(page.getByText("Добавить проверку и тест.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Ревью кода: принять" })).toBeVisible();
  await expect(page.getByText("статус: сдана → принята")).toBeVisible();

  await page.getByRole("link", { name: "Решения" }).click();
  const proposed = page.getByRole("article", { name: "LF-D-2" });
  await expect(proposed.getByText("Ранг 0 всегда на ведущем узле?")).toBeVisible();
  await expect(page.getByText("«да, conventional»").or(page.locator("q", { hasText: "да, conventional" }))).toBeVisible();
  await proposed.getByRole("button", { name: "Принять" }).click();
  await expect(page.getByText("Предложенных решений нет.", { exact: true })).toBeVisible();
  await expect(page.locator(".resolved li", { hasText: "LF-D-2" })).toContainText("да, ранг 0 на ведущем");

  await page.getByRole("link", { name: "Журнал" }).click();
  await expect(page.getByText("решение зафиксировано: принято").first()).toBeVisible();

  await page.getByRole("link", { name: "Документы" }).click();
  await page.getByRole("link", { name: "Коммиты" }).click();
  await page.getByRole("button", { name: "история" }).click();
  await expect(page.getByText("основание LF-D-1").first()).toBeVisible();
});
