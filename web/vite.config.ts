import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// В разработке `/api` уходит на сервис, запущенный `atlas serve` (или на ATLAS_API);
// на сервере это делает caddy.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": process.env.ATLAS_API ?? "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: ["./vitest.setup.ts"],
    css: false,
  },
});
