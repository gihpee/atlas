import { defineConfig, devices } from "@playwright/test";

// Сервис с засеянной базой (server/tests/e2e_serve.py) и Vite, который передаёт ему /api.
const API_PORT = 8765;
const WEB_PORT = 5199;

export default defineConfig({
  testDir: "e2e",
  // Тесты делят одну засеянную базу: по одному, чтобы не мешать друг другу.
  workers: 1,
  // В CI ошибки тестов уходят ещё и аннотациями: их видно без прав на логи job.
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: { baseURL: `http://localhost:${WEB_PORT}`, trace: "retain-on-failure" },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        // Уже установленный Chromium вместо скачивания сборки под эту версию Playwright.
        launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM || undefined },
      },
    },
  ],
  webServer: [
    {
      command: `exec .venv/bin/python -m tests.e2e_serve --port ${API_PORT} --credentials-file ../web/e2e/.owner`,
      cwd: "../server",
      url: `http://127.0.0.1:${API_PORT}/api/health`,
      timeout: 60_000,
      // SIGTERM даёт сервису удалить свою базу.
      gracefulShutdown: { signal: "SIGTERM", timeout: 10_000 },
    },
    {
      command: `npx vite --port ${WEB_PORT} --strictPort`,
      url: `http://localhost:${WEB_PORT}`,
      env: { ATLAS_API: `http://127.0.0.1:${API_PORT}` },
    },
  ],
});
