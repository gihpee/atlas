// Обращения к API сервиса. Типы — из src/api/schema.ts, который генерируется из схемы OpenAPI.
import type { components } from "./schema";

export type Schemas = components["schemas"];
export type TaskCard = Schemas["TaskCard"];
export type Decision = Schemas["DecisionView"];
export type Role = Schemas["ProjectView"]["role"];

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
  auth: () => request<Schemas["AuthConfig"]>("GET", "/api/auth"),
  me: () => request<Schemas["Me"]>("GET", "/api/me"),
  login: (name: string, password: string) => request<Schemas["Me"]>("POST", "/api/login", { name, password }),
  register: (body: Schemas["RegisterInput"]) => request<Schemas["Me"]>("POST", "/api/register", body),
  logout: () => request<void>("POST", "/api/logout"),
  logoutAll: () => request<void>("POST", "/api/logout-all"),
  password: (current: string, next: string) => request<void>("POST", "/api/password", { current, new: next }),
  keys: () => request<Schemas["KeyView"][]>("GET", "/api/keys"),
  newKey: (name: string) => request<Schemas["NewKey"]>("POST", "/api/keys", { name }),
  revokeKey: (id: number) => request<void>("DELETE", `/api/keys/${id}`),
  newProject: (key: string, name: string) => request<Schemas["ProjectView"]>("POST", "/api/projects", { key, name }),
  settings: (key: string) => request<Schemas["ProjectSettings"]>("GET", `${project(key)}/settings`),
  setRole: (key: string, name: string, role: Role) =>
    request<Schemas["ProjectSettings"]>("PUT", `${project(key)}/members/${encodeURIComponent(name)}`, { role }),
  removeMember: (key: string, name: string) =>
    request<void>("DELETE", `${project(key)}/members/${encodeURIComponent(name)}`),
  newInvite: (key: string, role: Role) => request<Schemas["NewInvite"]>("POST", `${project(key)}/invites`, { role }),
  revokeInvite: (key: string, id: number) => request<void>("DELETE", `${project(key)}/invites/${id}`),
  saveArea: (key: string, name: string, body: Schemas["AreaInput"]) =>
    request<Schemas["ProjectSettings"]>("PUT", `${project(key)}/areas/${encodeURIComponent(name)}`, body),
  removeArea: (key: string, name: string) => request<void>("DELETE", `${project(key)}/areas/${encodeURIComponent(name)}`),
  // Токен приглашения — в теле запроса: адреса запросов попадают в журнал сервера.
  previewInvite: (token: string) => request<Schemas["InvitePreview"]>("POST", "/api/invites/preview", { token }),
  acceptInvite: (token: string) => request<Schemas["ProjectView"]>("POST", "/api/invites/accept", { token }),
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
