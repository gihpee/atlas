import { afterEach, expect, test, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { App } from "./App";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("показывает, что сервис работает", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok" }))));

  render(<App />);

  expect(await screen.findByText("Сервис: работает")).toBeInTheDocument();
});

test("показывает, что сервис недоступен", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("network")));

  render(<App />);

  expect(await screen.findByText("Сервис: недоступен")).toBeInTheDocument();
});
