import { useEffect, useState } from "react";
import { AppShell } from "@astryxdesign/core/AppShell";
import { Badge } from "@astryxdesign/core/Badge";
import { Button } from "@astryxdesign/core/Button";
import { Center } from "@astryxdesign/core/Center";
import { HStack } from "@astryxdesign/core/HStack";
import { Heading } from "@astryxdesign/core/Heading";
import { useMediaQuery } from "@astryxdesign/core/hooks";
import { Icon } from "@astryxdesign/core/Icon";
import { Layout, LayoutContent } from "@astryxdesign/core/Layout";
import { List, ListItem } from "@astryxdesign/core/List";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { InternationalizationProvider } from "@astryxdesign/core/i18n";
import { LinkProvider } from "@astryxdesign/core/Link";
import { Theme } from "@astryxdesign/core/theme";
import ruRU from "@astryxdesign/core/locales/ru-RU.json";
import { TopNav, TopNavHeading, TopNavItem } from "@astryxdesign/core/TopNav";
import { VStack } from "@astryxdesign/core/VStack";
import { api, ApiError, type Schemas } from "./api/client";
import { defaultThemeSlug, themes } from "./astryx-themes";
import { AnchorLink } from "./components/AnchorLink";
import { Empty, Show } from "./components/common";
import { MarkGlyph } from "./components/glyphs";
import { DECISIONS_CHANGED, useLoad } from "./load";
import { BoardPage } from "./pages/Board";
import { DecisionsPage } from "./pages/Decisions";
import { DeferredPage } from "./pages/Deferred";
import { DocPage, DocsPage } from "./pages/Docs";
import { JournalPage } from "./pages/Journal";
import { Landing } from "./pages/Landing";
import { Login } from "./pages/Login";
import { SearchPage } from "./pages/Search";
import { TaskPage } from "./pages/Task";
import { href, type Route, useRoute } from "./router";

type ProjectRoute = Exclude<Route, { page: "home" } | { page: "login" }>;

const NAV = [
  ["board", "Доска"],
  ["decisions", "Решения"],
  ["docs", "Документы"],
  ["journal", "Журнал"],
  ["deferred", "Отложенное"],
] as const;

function Page({ route }: { route: ProjectRoute }) {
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

function Shell({ me, route, onLogout }: { me: Schemas["Me"]; route: ProjectRoute; onLogout: () => void }) {
  const isNarrow = useMediaQuery("(max-width: 767px)");
  const project = me.projects.find((p) => p.key === route.project);
  const logout = (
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
              <Text type="ref" color="secondary">
                {project ? `${project.key} ${project.name}` : route.project}
              </Text>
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
              {isNarrow && <HStack>{logout}</HStack>}
            </>
          }
          endContent={
            <>
              <SearchBox project={route.project} query={route.page === "search" ? route.query : ""} isNarrow={isNarrow} />
              {!isNarrow && <Text color="secondary">{me.human}</Text>}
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
            <Page route={route} />
          </LayoutContent>
        }
      />
    </AppShell>
  );
}

function Projects({ me }: { me: Schemas["Me"] }) {
  useEffect(() => {
    if (me.projects.length === 1) window.location.replace(href({ page: "board", project: me.projects[0].key }));
  }, [me]);
  return (
    <Center axis="both" padding={6} minHeight="100dvh">
      <VStack gap={4} width="100%" maxWidth={480}>
        <HStack gap={2} vAlign="center">
          <Icon icon={MarkGlyph} color="accent" size="lg" />
          <Heading level={1}>Atlas</Heading>
        </HStack>
        {me.projects.length ? (
          <List hasDividers header={<Heading level={2}>Проекты</Heading>}>
            {me.projects.map((p) => (
              <ListItem
                key={p.key}
                href={href({ page: "board", project: p.key })}
                label={p.name}
                startContent={<Text type="ref">{p.key}</Text>}
              />
            ))}
          </List>
        ) : (
          <Empty
            title="Проектов нет: atlas add-project."
            hint="Проект заводит команда на сервере Atlas; потом он появится здесь."
          />
        )}
      </VStack>
    </Center>
  );
}

function Root() {
  const route = useRoute();
  const [session, setSession] = useState(0);
  const me = useLoad(() => api.me(), [session]);
  const again = () => setSession((n) => n + 1);

  if (me.error instanceof ApiError && me.error.status === 401) {
    if (route.page === "home") return <Landing />;
    return <Login onDone={again} />;
  }
  return (
    <Show loaded={me}>
      {(data) =>
        route.page === "home" || route.page === "login" ? (
          <Projects me={data} />
        ) : (
          <Shell me={data} route={route} onLogout={again} />
        )
      }
    </Show>
  );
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
