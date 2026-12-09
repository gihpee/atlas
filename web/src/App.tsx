import { useEffect, useState } from "react";
import { AppShell } from "@astryxdesign/core/AppShell";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { HStack } from "@astryxdesign/core/HStack";
import { useMediaQuery } from "@astryxdesign/core/hooks";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent } from "@astryxdesign/core/Layout";
import { Link } from "@astryxdesign/core/Link";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { InternationalizationProvider } from "@astryxdesign/core/i18n";
import { LinkProvider } from "@astryxdesign/core/Link";
import { Theme } from "@astryxdesign/core/theme";
import ruRU from "@astryxdesign/core/locales/ru-RU.json";
import { TopNav, TopNavHeading, TopNavItem } from "@astryxdesign/core/TopNav";
import { api, ApiError, type Schemas } from "./api/client";
import { defaultThemeSlug, themes } from "./astryx-themes";
import { AnchorLink } from "./components/AnchorLink";
import { Show } from "./components/common";
import { MarkGlyph } from "./components/glyphs";
import { DECISIONS_CHANGED, useLoad } from "./load";
import { BoardPage } from "./pages/Board";
import { DecisionsPage } from "./pages/Decisions";
import { DeferredPage } from "./pages/Deferred";
import { DocPage, DocsPage } from "./pages/Docs";
import { JournalPage } from "./pages/Journal";
import { AccountPage } from "./pages/Account";
import { Landing } from "./pages/Landing";
import { AcceptInvite, InviteGate, Login, Register } from "./pages/Login";
import { ProjectsPage } from "./pages/Projects";
import { SettingsPage } from "./pages/Settings";
import { SearchPage } from "./pages/Search";
import { TaskPage } from "./pages/Task";
import { href, type Route, useRoute } from "./router";

type ProjectRoute = Extract<Route, { project: string }>;

const NAV = [
  ["board", "Доска"],
  ["decisions", "Решения"],
  ["docs", "Документы"],
  ["journal", "Журнал"],
  ["deferred", "Отложенное"],
  ["settings", "Настройки"],
] as const;

function Page({ route, me, onChange }: { route: ProjectRoute; me: Schemas["Me"]; onChange: () => void }) {
  const role = me.projects.find((p) => p.key === route.project)?.role;
  switch (route.page) {
    case "settings":
      return <SettingsPage project={route.project} me={me.human} onLeft={onChange} />;
    case "board":
      return <BoardPage project={route.project} />;
    case "task":
      return <TaskPage project={route.project} number={route.number} />;
    case "decisions":
      return <DecisionsPage project={route.project} canDecide={role !== "member"} />;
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

/** Знак и имя сервиса. */
export function Brand() {
  return (
    <TopNavHeading
      heading="Atlas"
      headingHref="#/"
      logo={<Icon icon={MarkGlyph} color="accent" size="lg" />}
    />
  );
}

function SearchBox({ project, query, isNarrow }: { project: string; query: string; isNarrow: boolean }) {
  const [text, setText] = useState(query);
  useEffect(() => setText(query), [query]);
  function submit() {
    if (text.trim()) window.location.hash = href({ page: "search", project, query: text.trim() });
  }
  return (
    <HStack as="search" vAlign="center">
      <TextInput
        type="search"
        label="Поиск"
        isLabelHidden
        placeholder="Поиск"
        startIcon="search"
        value={text}
        onChange={setText}
        onEnter={submit}
        enterKeyHint="search"
        size="sm"
        width={isNarrow ? 150 : 240}
      />
    </HStack>
  );
}

/** Сколько решений ждут владельца: число у пункта «Решения». */
function usePending(project: string): number {
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const bump = () => setVersion((n) => n + 1);
    window.addEventListener(DECISIONS_CHANGED, bump);
    return () => window.removeEventListener(DECISIONS_CHANGED, bump);
  }, []);
  const pending = useLoad(() => api.decisions(project, ["proposed"]), [project, version]);
  return pending.data?.length ?? 0;
}

function LogoutButton({ me, isNarrow, onLogout }: { me: Schemas["Me"]; isNarrow: boolean; onLogout: () => void }) {
  return (
    <Button
      variant="ghost"
      size="sm"
      label={isNarrow ? `выйти (${me.human})` : "выйти"}
      onClick={() =>
        api.logout().then(() => {
          window.location.hash = "#/";
          onLogout();
        })
      }
    />
  );
}

/** Имя вошедшего: ссылка на аккаунт с ключами. */
function AccountLink({ me }: { me: Schemas["Me"] }) {
  return (
    <Link href={href({ page: "account" })} color="secondary">
      {me.human}
    </Link>
  );
}

function Shell({ me, route, onLogout }: { me: Schemas["Me"]; route: ProjectRoute; onLogout: () => void }) {
  const isNarrow = useMediaQuery("(max-width: 767px)");
  const project = me.projects.find((p) => p.key === route.project);
  const logout = <LogoutButton me={me} isNarrow={isNarrow} onLogout={onLogout} />;
  const section = route.page === "task" ? "board" : route.page === "doc" ? "docs" : route.page;
  const pending = usePending(route.project);
  return (
    <AppShell
      height="auto"
      variant="section"
      contentPadding={0}
      topNav={
        <TopNav
          label="Разделы проекта"
          heading={<Brand />}
          startContent={
            <>
              <Link href={href({ page: "projects" })} type="ref" color="secondary">
                {project ? `${project.key} ${project.name}` : route.project}
              </Link>
              {NAV.map(([page, title]) => (
                <TopNavItem
                  key={page}
                  label={title}
                  href={href({ page, project: route.project } as Route)}
                  isSelected={section === page}
                >
                  {page === "decisions" && pending > 0 ? (
                    <HStack as="span" gap={1} vAlign="center">
                      <Text>{title}</Text>
                      <Badge variant="info" label={pending} />
                    </HStack>
                  ) : undefined}
                </TopNavItem>
              ))}
              {isNarrow && (
                <HStack gap={2} vAlign="center">
                  <AccountLink me={me} />
                  {logout}
                </HStack>
              )}
            </>
          }
          endContent={
            <>
              <SearchBox project={route.project} query={route.page === "search" ? route.query : ""} isNarrow={isNarrow} />
              {!isNarrow && <AccountLink me={me} />}
              {!isNarrow && logout}
            </>
          }
        />
      }
    >
      <Layout
        height="auto"
        contentWidth={1280}
        content={
          <LayoutContent isScrollable={false} padding={6}>
            <Page route={route} me={me} onChange={onLogout} />
          </LayoutContent>
        }
      />
    </AppShell>
  );
}

/** Страницы человека вне проекта: проекты и аккаунт. */
function PersonalShell({ me, page, onChange }: { me: Schemas["Me"]; page: "projects" | "account"; onChange: () => void }) {
  const isNarrow = useMediaQuery("(max-width: 767px)");
  return (
    <AppShell
      height="auto"
      variant="section"
      contentPadding={0}
      topNav={
        <TopNav
          label="Разделы"
          heading={<Brand />}
          startContent={
            <>
              <TopNavItem label="Проекты" href={href({ page: "projects" })} isSelected={page === "projects"} />
              <TopNavItem label="Аккаунт" href={href({ page: "account" })} isSelected={page === "account"} />
            </>
          }
          endContent={
            <>
              {!isNarrow && <Text color="secondary">{me.human}</Text>}
              <LogoutButton me={me} isNarrow={isNarrow} onLogout={onChange} />
            </>
          }
        />
      }
    >
      <Layout
        height="auto"
        contentWidth={1280}
        content={
          <LayoutContent isScrollable={false} padding={6}>
            {page === "projects" ? <ProjectsPage me={me} onChange={onChange} /> : <AccountPage me={me} onLogout={onChange} />}
          </LayoutContent>
        }
      />
    </AppShell>
  );
}

/** После входа: единственный проект открывается сразу, иначе — список проектов. */
function Home({ me, onChange }: { me: Schemas["Me"]; onChange: () => void }) {
  const only = me.projects.length === 1 ? me.projects[0].key : undefined;
  useEffect(() => {
    if (only) window.location.replace(href({ page: "board", project: only }));
  }, [only]);
  return only ? null : <PersonalShell me={me} page="projects" onChange={onChange} />;
}

function SignedIn({ me, route, onChange }: { me: Schemas["Me"]; route: Route; onChange: () => void }) {
  switch (route.page) {
    case "home":
    case "login":
    case "register":
      return <Home me={me} onChange={onChange} />;
    case "projects":
    case "account":
      return <PersonalShell me={me} page={route.page} onChange={onChange} />;
    case "invite":
      return <AcceptInvite token={route.token} onDone={onChange} />;
    default:
      return <Shell me={me} route={route} onLogout={onChange} />;
  }
}

function Root() {
  const route = useRoute();
  const [session, setSession] = useState(0);
  const me = useLoad(() => api.me(), [session]);
  const again = () => setSession((n) => n + 1);

  if (me.error instanceof ApiError && me.error.status === 401) {
    switch (route.page) {
      case "home":
        return <Landing />;
      case "register":
        return <Register onDone={again} />;
      case "invite":
        return <InviteGate token={route.token} onDone={again} />;
      default:
        return <Login onDone={again} />;
    }
  }
  return <Show loaded={me}>{(data) => <SignedIn me={data} route={route} onChange={again} />}</Show>;
}

export function App() {
  return (
    <InternationalizationProvider locale="ru-RU" messages={{ "ru-RU": ruRU }}>
      <Theme theme={themes[defaultThemeSlug]}>
        <LinkProvider component={AnchorLink}>
          <Root />
        </LinkProvider>
      </Theme>
    </InternationalizationProvider>
  );
}
