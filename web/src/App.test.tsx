import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { Markdown } from "./components/Markdown";
import { href, parse } from "./router";

type Handler = (init?: RequestInit) => { status?: number; body?: unknown };

let routes: Record<string, Handler>;
let calls: { url: string; init?: RequestInit }[];

beforeEach(() => {
  calls = [];
  routes = { "GET /api/me": () => ({ body: { human: "boss", projects: [{ key: "LF", name: "Looma Float" }] } }) };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, init });
      const handler = routes[`${init?.method ?? "GET"} ${url}`];
      if (!handler) return new Response(JSON.stringify({ error: "not_found", message: url }), { status: 404 });
      const { status = 200, body } = handler(init);
      return new Response(status === 204 ? null : JSON.stringify(body), { status });
    }),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const card = (ref: string, title: string, blocked: string[] = []) => ({
  ref,
  title,
  status: "ready",
  round: 1,
  areas: ["orchestrator"],
  blocked,
});

test("без входа показывает лендинг, форму ключа и входит", async () => {
  let loggedIn = false;
  routes["GET /api/me"] = () =>
    loggedIn ? { body: { human: "boss", projects: [] } } : { status: 401, body: { error: "session_required", message: "вход" } };
  routes["POST /api/login"] = (init) => {
    loggedIn = JSON.parse(String(init?.body)).key === "atlas_key";
    return loggedIn ? { body: { human: "boss", projects: [] } } : { status: 401, body: { error: "x", message: "Ключ не подошёл." } };
  };

  render(<App />);
  expect(await screen.findByRole("heading", { name: "Карта проекта, которую ведут агенты" })).toBeInTheDocument();
  fireEvent.click(screen.getAllByRole("link", { name: "Войти" })[0]);
  const input = await screen.findByLabelText("Ключ доступа");
  fireEvent.change(input, { target: { value: "wrong" } });
  fireEvent.click(screen.getByText("Войти"));
  expect(await screen.findByText("Ключ не подошёл.")).toBeInTheDocument();

  fireEvent.change(input, { target: { value: "atlas_key" } });
  fireEvent.click(screen.getByText("Войти"));
  expect(await screen.findByText("Проектов нет: atlas add-project.")).toBeInTheDocument();
});

test("доска показывает колонки и причину блокировки", async () => {
  routes["GET /api/projects/LF/board"] = () => ({
    body: {
      columns: { ready: [card("LF-1", "Топологии", ["ждёт решения LF-D-2 «Кэш»"])], in_progress: [], submitted: [], deployed: [], accepted: [] },
      drafts: [card("LF-3", "Черновик")],
      cancelled: [],
    },
  });
  window.location.hash = "#/LF";

  render(<App />);
  const ready = await screen.findByRole("region", { name: "Готова" });
  expect(within(ready).getByText("Топологии")).toBeInTheDocument();
  expect(within(ready).getByText("ждёт решения LF-D-2 «Кэш»")).toBeInTheDocument();
  expect(screen.getByText("Черновики")).toBeInTheDocument();
});

test("принятие решения отправляет версию, которую видел владелец", async () => {
  const decision = {
    ref: "LF-D-2",
    title: "Кэш",
    status: "proposed",
    question: "Нужен ли **кэш**?",
    options: [],
    choice: null,
    default_choice: "нет",
    affects: [],
    waiting_tasks: ["LF-1"],
    supersedes: null,
    superseded_by: null,
    proposed_by: "boss",
    resolved_by: null,
    quote: null,
    resolved_at: null,
    source: null,
    version: 3,
    created_at: "2026-12-08T10:00:00Z",
  };
  let resolved = false;
  routes["GET /api/projects/LF/decisions?status=proposed"] = () => ({ body: resolved ? [] : [decision] });
  routes["GET /api/projects/LF/decisions?status=accepted&status=rejected&status=superseded"] = () => ({
    body: resolved ? [{ ...decision, status: "accepted", choice: "нет", resolved_by: "boss", resolved_at: "2026-12-08T11:00:00Z" }] : [],
  });
  routes["POST /api/projects/LF/decisions/2/resolve"] = () => {
    resolved = true;
    return { body: {} };
  };
  window.location.hash = "#/LF/decisions";

  render(<App />);
  const item = await screen.findByRole("article", { name: "LF-D-2" });
  expect(within(item).getByText("кэш").tagName).toBe("STRONG");
  fireEvent.click(within(item).getByText("Принять"));

  expect(await screen.findByText("Предложенных решений нет.")).toBeInTheDocument();
  const post = calls.find((call) => call.init?.method === "POST");
  expect(JSON.parse(String(post?.init?.body))).toEqual({ outcome: "accept", choice: null, base_version: 3 });
});

test("markdown не исполняет встроенный HTML", () => {
  const { container } = render(<Markdown text={'Текст <script>alert(1)</script> <img src=x onerror="alert(2)"> **жирный**'} />);
  expect(container.querySelector("script")).toBeNull();
  expect(container.querySelector("img")).toBeNull();
  expect(container.querySelector("strong")?.textContent).toBe("жирный");
});

test("маршруты разбираются и собираются обратно", async () => {
  for (const hash of ["#/LF", "#/LF/tasks/42", "#/LF/docs/concept/catalog", "#/LF/journal/2026-12", "#/LF/search?q=%D0%B2%D0%B5%D1%81"]) {
    expect(href(parse(hash))).toBe(hash);
  }
  await act(async () => undefined);
});
