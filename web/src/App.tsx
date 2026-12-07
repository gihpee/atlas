import { type FormEvent, useEffect, useState } from "react";
import { api, ApiError, type Schemas } from "./api/client";
import { Show } from "./components/common";
import { useLoad } from "./load";
import { BoardPage } from "./pages/Board";
import { DecisionsPage } from "./pages/Decisions";
import { DeferredPage } from "./pages/Deferred";
import { DocPage, DocsPage } from "./pages/Docs";
import { JournalPage } from "./pages/Journal";
import { Login } from "./pages/Login";
import { SearchPage } from "./pages/Search";
import { TaskPage } from "./pages/Task";
import { href, type Route, useRoute } from "./router";

const NAV = [
  ["board", "Доска"],
  ["decisions", "Решения"],
  ["docs", "Документы"],
  ["journal", "Журнал"],
  ["deferred", "Отложенное"],
] as const;

function Page({ route }: { route: Exclude<Route, { page: "home" }> }) {
  switch (route.page) {
    case "board":
      return <BoardPage project={route.project} />;
    case "task":
      return <TaskPage project={route.project} number={route.number} />;
    case "decisions":
      return <DecisionsPage project={route.project} />;
    case "docs":
      return <DocsPage project={route.project} />;
    case "doc":
      return <DocPage project={route.project} slug={route.slug} />;
    case "journal":
      return <JournalPage project={route.project} month={route.month} />;
    case "deferred":
      return <DeferredPage project={route.project} />;
    case "search":
      return <SearchPage project={route.project} query={route.query} />;
  }
}

function SearchBox({ project, query }: { project: string; query: string }) {
  const [text, setText] = useState(query);
  useEffect(() => setText(query), [query]);
  function submit(event: FormEvent) {
    event.preventDefault();
    if (text.trim()) window.location.hash = href({ page: "search", project, query: text.trim() });
  }
  return (
    <form className="search" onSubmit={submit} role="search">
      <input aria-label="Поиск" placeholder="Поиск" value={text} onChange={(e) => setText(e.target.value)} />
    </form>
  );
}

function Shell({ me, route, onLogout }: { me: Schemas["Me"]; route: Exclude<Route, { page: "home" }>; onLogout: () => void }) {
  const project = me.projects.find((p) => p.key === route.project);
  const section = route.page === "task" ? "board" : route.page === "doc" ? "docs" : route.page;
  return (
    <>
      <header className="top">
        <a className="brand" href="#/">
          Atlas
        </a>
        <span className="project">{project ? `${project.key} · ${project.name}` : route.project}</span>
        <nav>
          {NAV.map(([page, title]) => (
            <a
              key={page}
              href={href({ page, project: route.project } as Route)}
              aria-current={section === page ? "page" : undefined}
            >
              {title}
            </a>
          ))}
        </nav>
        <SearchBox project={route.project} query={route.page === "search" ? route.query : ""} />
        <span className="muted">{me.human}</span>
        <button className="link" onClick={() => api.logout().then(onLogout)}>
          выйти
        </button>
      </header>
      <main>
        <Page route={route} />
      </main>
    </>
  );
}

function Projects({ me }: { me: Schemas["Me"] }) {
  useEffect(() => {
    if (me.projects.length === 1) window.location.replace(href({ page: "board", project: me.projects[0].key }));
  }, [me]);
  return (
    <main className="login">
      <h1>Atlas</h1>
      {me.projects.length ? (
        <ul>
          {me.projects.map((p) => (
            <li key={p.key}>
              <a href={href({ page: "board", project: p.key })}>
                {p.key} · {p.name}
              </a>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">Проектов нет: atlas add-project.</p>
      )}
    </main>
  );
}

export function App() {
  const route = useRoute();
  const [session, setSession] = useState(0);
  const me = useLoad(() => api.me(), [session]);
  const again = () => setSession((n) => n + 1);

  if (me.error instanceof ApiError && me.error.status === 401) {
    return <Login onDone={again} />;
  }
  return (
    <Show loaded={me}>
      {(data) => (route.page === "home" ? <Projects me={data} /> : <Shell me={data} route={route} onLogout={again} />)}
    </Show>
  );
}
