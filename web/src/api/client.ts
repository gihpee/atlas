// Обращения к API сервиса. Типы — из src/api/schema.ts, который генерируется из схемы OpenAPI.
import type { components } from "./schema";

export type Schemas = components["schemas"];
export type TaskCard = Schemas["TaskCard"];
export type Decision = Schemas["DecisionView"];

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 204) {
    return undefined as T;
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new ApiError(response.status, data.error ?? "error", data.message ?? `Ошибка ${response.status}`);
  }
  return data as T;
}

const project = (key: string) => `/api/projects/${encodeURIComponent(key)}`;

export const api = {
  me: () => request<Schemas["Me"]>("GET", "/api/me"),
  login: (key: string) => request<Schemas["Me"]>("POST", "/api/login", { key }),
  logout: () => request<void>("POST", "/api/logout"),
  board: (key: string) => request<Schemas["Board"]>("GET", `${project(key)}/board`),
  task: (key: string, number: number) => request<Schemas["TaskPage"]>("GET", `${project(key)}/tasks/${number}`),
  decisions: (key: string, statuses: string[]) =>
    request<Decision[]>("GET", `${project(key)}/decisions?${statuses.map((s) => `status=${s}`).join("&")}`),
  resolve: (key: string, number: number, body: Schemas["ResolveInput"]) =>
    request<Decision>("POST", `${project(key)}/decisions/${number}/resolve`, body),
  docs: (key: string) => request<Schemas["DocSummary"][]>("GET", `${project(key)}/docs`),
  doc: (key: string, slug: string) => request<Schemas["DocView"]>("GET", `${project(key)}/docs/${slug}`),
  history: (key: string, slug: string, section: string) =>
    request<Schemas["SectionVersionView"][]>("GET", `${project(key)}/docs/${slug}/sections/${section}/history`),
  months: (key: string) => request<Schemas["Month"][]>("GET", `${project(key)}/journal/months`),
  journal: (key: string, month: string) =>
    request<Schemas["EventView"][]>("GET", `${project(key)}/journal?month=${month}`),
  deferred: (key: string) => request<Schemas["DeferredView"][]>("GET", `${project(key)}/deferred`),
  search: (key: string, q: string) =>
    request<Schemas["Hit"][]>("GET", `${project(key)}/search?q=${encodeURIComponent(q)}`),
};
