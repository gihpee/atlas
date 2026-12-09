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
  routes = {
    "GET /api/me": () => ({ body: { human: "boss", projects: [{ key: "LF", name: "Looma Float", role: "owner" }] } }),
    "GET /api/auth": () => ({ body: { signup: "open" } }),
  };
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

const unauthorized = { status: 401, body: { error: "session_required", message: "вход" } };

test("без входа показывает лендинг, форму входа и входит по имени и паролю", async () => {
  let loggedIn = false;
  routes["GET /api/me"] = () => (loggedIn ? { body: { human: "boss", projects: [] } } : unauthorized);
  routes["POST /api/login"] = (init) => {
    const body = JSON.parse(String(init?.body));
    loggedIn = body.name === "boss" && body.password === "correct horse";
    return loggedIn ? { body: { human: "boss", projects: [] } } : { status: 401, body: { error: "x", message: "Имя или пароль не подошли." } };
  };

  render(<App />);
  expect(await screen.findByRole("heading", { name: "Карта проекта, которую ведут агенты" })).toBeInTheDocument();
  fireEvent.click(screen.getAllByRole("link", { name: "Войти" })[0]);
  fireEvent.change(await screen.findByLabelText("Имя"), { target: { value: "boss" } });
  const password = screen.getByLabelText("Пароль");
  fireEvent.change(password, { target: { value: "wrong" } });
  fireEvent.click(screen.getByRole("button", { name: "Войти" }));
  expect(await screen.findByText("Имя или пароль не подошли.")).toBeInTheDocument();
  expect(screen.queryByText(/Ключ доступа/)).toBeNull();

  fireEvent.change(password, { target: { value: "correct horse" } });
  fireEvent.click(screen.getByRole("button", { name: "Войти" }));
  expect(await screen.findByRole("heading", { name: "Первый проект" })).toBeInTheDocument();
});

test("регистрация ведёт к первому проекту и его настройкам", async () => {
  let me: unknown = null;
  routes["GET /api/me"] = () => (me ? { body: me } : unauthorized);
  routes["POST /api/register"] = (init) => {
    expect(JSON.parse(String(init?.body))).toEqual({ name: "anna", password: "long password", invite: null });
    me = { human: "anna", projects: [] };
    return { body: me };
  };
  routes["POST /api/projects"] = (init) => {
    expect(JSON.parse(String(init?.body))).toEqual({ key: "LF", name: "Looma Float" });
    me = { human: "anna", projects: [{ key: "LF", name: "Looma Float", role: "owner" }] };
    return { body: { key: "LF", name: "Looma Float", role: "owner" } };
  };
  routes["GET /api/projects/LF/settings"] = () => ({
    body: {
      key: "LF",
      name: "Looma Float",
      role: "owner",
      members: [{ name: "anna", role: "owner", added_at: "2026-12-09T10:00:00Z" }],
      invites: [],
      areas: [],
      repos: [],
    },
  });
  window.location.hash = "#/register";

  render(<App />);
  fireEvent.change(await screen.findByLabelText("Имя"), { target: { value: "anna" } });
  fireEvent.change(screen.getByLabelText("Пароль"), { target: { value: "long password" } });
  fireEvent.click(screen.getByRole("button", { name: "Зарегистрироваться" }));

  expect(await screen.findByRole("heading", { name: "Первый проект" })).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Ключ"), { target: { value: "lf" } });
  fireEvent.change(screen.getByLabelText("Название"), { target: { value: "Looma Float" } });
  fireEvent.click(screen.getByRole("button", { name: "Завести проект" }));
  expect(await screen.findByRole("heading", { name: "Настройки проекта" })).toBeInTheDocument();
  expect(screen.getByText("anna (вы)")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Приглашения" })).toBeInTheDocument();
});

test("ключ показывается один раз, отзыв в два нажатия", async () => {
  let keys = [{ id: 1, name: "ноутбук", created_at: "2026-12-09T10:00:00Z", last_used_at: null }];
  routes["GET /api/keys"] = () => ({ body: keys });
  routes["POST /api/keys"] = () => {
    const key = { id: 2, name: "сервер", created_at: "2026-12-09T11:00:00Z", last_used_at: null };
    keys = [key, ...keys];
    return { body: { key, secret: "atlas_secret_once" } };
  };
  routes["DELETE /api/keys/1"] = () => {
    keys = keys.filter((k) => k.id !== 1);
    return { status: 204 };
  };
  window.location.hash = "#/account";

  render(<App />);
  expect(await screen.findByText("ноутбук")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Имя ключа"), { target: { value: "сервер" } });
  fireEvent.click(screen.getByRole("button", { name: "Выпустить ключ" }));
  expect(await screen.findByText("atlas_secret_once")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Ключ сохранён" }));
  expect(screen.queryByText("atlas_secret_once")).toBeNull();

  const row = screen.getByText("ноутбук").closest("li")!;
  fireEvent.click(within(row).getByRole("button", { name: "Отозвать" }));
  expect(calls.some((call) => call.init?.method === "DELETE")).toBe(false);
  fireEvent.click(within(row).getByRole("button", { name: "Точно отозвать" }));
  await screen.findByText("сервер");
  await act(async () => undefined);
  expect(screen.queryByText("ноутбук")).toBeNull();
});

test("участник видит предложенные решения без кнопок ответа", async () => {
  routes["GET /api/me"] = () => ({ body: { human: "anna", projects: [{ key: "LF", name: "Looma Float", role: "member" }] } });
  routes["GET /api/projects/LF/decisions?status=proposed"] = () => ({ body: [decision] });
  routes["GET /api/projects/LF/decisions?status=accepted&status=rejected&status=superseded"] = () => ({ body: [] });
  window.location.hash = "#/LF/decisions";

  render(<App />);
  const item = await screen.findByRole("article", { name: "LF-D-2" });
  expect(within(item).getByText("Решение фиксирует владелец проекта.")).toBeInTheDocument();
  expect(within(item).queryByText("Принять")).toBeNull();
});

test("приглашение до входа показывает проект и регистрирует с токеном", async () => {
  let me: unknown = null;
  routes["GET /api/me"] = () => (me ? { body: me } : unauthorized);
  routes["POST /api/invites/preview"] = () => ({
    body: { project_key: "LF", project_name: "Looma Float", role: "member", invited_by: "boss" },
  });
  routes["POST /api/register"] = (init) => {
    expect(JSON.parse(String(init?.body)).invite).toBe("inv_token");
    me = { human: "anna", projects: [{ key: "LF", name: "Looma Float", role: "member" }] };
    return { body: me };
  };
  routes["GET /api/projects/LF/board"] = () => ({
    body: { columns: { ready: [], in_progress: [], submitted: [], deployed: [], accepted: [] }, drafts: [], cancelled: [] },
  });
  window.location.hash = "#/invite/inv_token";

  render(<App />);
  expect(await screen.findByText(/зовёт в проект/)).toHaveTextContent("boss зовёт в проект LF «Looma Float», роль — участник.");
  fireEvent.change(screen.getByLabelText("Имя"), { target: { value: "anna" } });
  fireEvent.change(screen.getByLabelText("Пароль"), { target: { value: "long password" } });
  fireEvent.click(screen.getByRole("button", { name: "Зарегистрироваться" }));
  expect(await screen.findByRole("region", { name: "Готова" })).toBeInTheDocument();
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
