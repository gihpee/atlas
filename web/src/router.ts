// Маршруты в hash: сервер отдаёт один index.html без настройки маршрутов.
import { useEffect, useState } from "react";

export type Route =
  | { page: "home" }
  | { page: "login" }
  | { page: "register" }
  | { page: "projects" }
  | { page: "account" }
  | { page: "invite"; token: string }
  | { page: "settings"; project: string }
  | { page: "board"; project: string }
  | { page: "task"; project: string; number: number }
  | { page: "decisions"; project: string }
  | { page: "docs"; project: string }
  | { page: "doc"; project: string; slug: string }
  | { page: "journal"; project: string; month?: string }
  | { page: "deferred"; project: string }
  | { page: "search"; project: string; query: string };

export function parse(hash: string): Route {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?");
  const [project, page, ...rest] = path.split("/").map(decodeURIComponent);
  if (!project) return { page: "home" };
  // Ключи проектов — заглавные буквы, поэтому строчные слова не пересекаются с проектами.
  if (project === "login" && !page) return { page: "login" };
  if (project === "register" && !page) return { page: "register" };
  if (project === "projects" && !page) return { page: "projects" };
  if (project === "account" && !page) return { page: "account" };
  if (project === "invite" && page) return { page: "invite", token: page };
  switch (page) {
    case "tasks":
      return { page: "task", project, number: Number(rest[0]) };
    case "decisions":
      return { page: "decisions", project };
    case "docs":
      return rest.length ? { page: "doc", project, slug: rest.join("/") } : { page: "docs", project };
    case "journal":
      return { page: "journal", project, month: rest[0] };
    case "deferred":
      return { page: "deferred", project };
    case "settings":
      return { page: "settings", project };
    case "search":
      return { page: "search", project, query: new URLSearchParams(query).get("q") ?? "" };
    default:
      return { page: "board", project };
  }
}

export function href(route: Route): string {
  switch (route.page) {
    case "home":
      return "#/";
    case "login":
    case "register":
    case "projects":
    case "account":
      return `#/${route.page}`;
    case "invite":
      return `#/invite/${encodeURIComponent(route.token)}`;
    case "board":
      return `#/${route.project}`;
    case "task":
      return `#/${route.project}/tasks/${route.number}`;
    case "doc":
      return `#/${route.project}/docs/${route.slug}`;
    case "journal":
      return `#/${route.project}/journal${route.month ? `/${route.month}` : ""}`;
    case "search":
      return `#/${route.project}/search?q=${encodeURIComponent(route.query)}`;
    default:
      return `#/${route.project}/${route.page}`;
  }
}

/** Ссылка на сущность по идентификатору: LF-42, LF-D-7, concept/catalog#weights. */
export function refHref(project: string, ref: string): string | null {
  const task = ref.match(/^[A-Z][A-Z0-9]+-(\d+)$/);
  if (task) return href({ page: "task", project, number: Number(task[1]) });
  if (/^[A-Z][A-Z0-9]+-D-\d+$/.test(ref)) return `${href({ page: "decisions", project })}`;
  if (/^[A-Z][A-Z0-9]+-B-\d+$/.test(ref)) return href({ page: "deferred", project });
  const doc = ref.match(/^([a-z0-9][a-z0-9/-]*)(?:#[a-z0-9-]+)?$/);
  if (doc) return href({ page: "doc", project, slug: doc[1] });
  return null;
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parse(window.location.hash));
  useEffect(() => {
    const update = () => setRoute(parse(window.location.hash));
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return route;
}
