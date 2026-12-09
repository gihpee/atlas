// Публичная страница до входа. Факты — только из README.md и docs/DESIGN.md.
import type { ReactNode } from "react";
import { AppShell } from "@astryxdesign/core/AppShell";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Center } from "@astryxdesign/core/Center";
import { CodeBlock } from "@astryxdesign/core/CodeBlock";
import { Divider } from "@astryxdesign/core/Divider";
import { Grid } from "@astryxdesign/core/Grid";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { useMediaQuery } from "@astryxdesign/core/hooks";
import { Icon } from "@astryxdesign/core/Icon";
import { Link } from "@astryxdesign/core/Link";
import { Section } from "@astryxdesign/core/Section";
import { StackItem } from "@astryxdesign/core/Stack";
import { proportional, Table } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { TopNav, TopNavItem } from "@astryxdesign/core/TopNav";
import { VStack } from "@astryxdesign/core/VStack";
import { api, type TaskCard } from "../api/client";
import { Brand } from "../App";
import { StatusGlyph } from "../components/common";
import { useLoad } from "../load";
import { MarkGlyph, RoundGlyph } from "../components/glyphs";
import { href } from "../router";
import { BoardColumns, type Columns } from "./Board";

const INSTALL = "/plugin install atlas --marketplace gihpee/atlas";
const LOGIN = href({ page: "login" });
const REGISTER = href({ page: "register" });

const card = (ref: string, title: string, round: number, areas: string, blocked?: string): TaskCard => ({
  ref,
  title,
  round,
  status: "ready",
  areas: areas.split(", "),
  blocked: blocked ? [blocked] : [],
});

/** Пример доски по заданиям Looma Float. */
const EXAMPLE: Columns = {
  ready: [card("LF-51", "Распределитель ресурсов между моделями", 1, "orchestrator", "ждёт решения LF-D-14")],
  in_progress: [card("LF-49", "Окружения движков", 1, "engines"), card("LF-50", "Топология движков", 2, "engines, orchestrator")],
  submitted: [card("LF-48", "Обобщение рецептов и языков", 1, "recipes, kit")],
  deployed: [card("LF-46", "Очистка кода", 2, "web, orchestrator")],
  accepted: [
    card("LF-45", "Хвосты перехода", 1, "orchestrator"),
    card("LF-42", "Переход площадки на новое устройство каталога", 6, "orchestrator, web, kit"),
  ],
};

const ROLES = [
  ["Владелец", "Принимает решения по проекту: в разговоре с координатором или кнопкой в очереди решений."],
  ["Координатор", "Записывает решения, пишет брифы, запускает исполнителей и разбирает их находки."],
  ["Исполнитель", "Работает по брифу из Atlas и сдаёт отчёт круга с находками."],
  ["Проверяющий", "Ревью кода или приёмка на стенде. Замечания возвращают задачу на следующий круг."],
] as const;

/** Коммит 504bdc7 из этого репозитория. */
const COMMIT = `feat(mcp): строка atlas.mcp на каждый отказ операции

WARNING с полями op, human, role, code, error. Имя операции берётся
из обёртки над tool, роль — после resolve_session (иначе "-").
Ключи доступа и сессии в строку не попадают, переводы строк в тексте
заменяются пробелом.

Atlas-Task: ATL-1

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`;

type Pack = { what: string; coordinator: string; executor: string; reviewer: string };
const yes = "да";
const PACKS: Pack[] = [
  { what: "Правила проекта", coordinator: yes, executor: yes, reviewer: yes },
  { what: "Доска и решения, которые ждут владельца", coordinator: yes, executor: "", reviewer: "" },
  { what: "События с прошлой сессии и коммиты без задачи", coordinator: yes, executor: "", reviewer: "" },
  { what: "Бриф и решения задачи целиком", coordinator: "", executor: yes, reviewer: yes },
  { what: "Уроки по областям кода задачи", coordinator: "", executor: yes, reviewer: yes },
  { what: "Открытые находки", coordinator: yes, executor: yes, reviewer: yes },
  { what: "Сданные отчёты круга", coordinator: yes, executor: "", reviewer: yes },
  { what: "Коммиты задачи", coordinator: "", executor: "", reviewer: yes },
];

type Step = { title: string; code?: string; note: string };

/** Шаги подключения: на открытом сервисе аккаунт и ключ заводятся в вебе, иначе их выдаёт администратор. */
function steps(canRegister: boolean): Step[] {
  const origin = window.location.origin;
  return [
    canRegister
      ? {
          title: "Аккаунт и ключ",
          note: "Регистрация, проект, ключ в разделе «Аккаунт». Ключ показывается один раз, потерянный отзывается там же.",
        }
      : {
          title: "Аккаунт и ключ",
          code: "atlas add-human <имя>\natlas set-password <имя>",
          note: "Аккаунт заводит администратор сервера, ключи человек выпускает сам в разделе «Аккаунт».",
        },
    { title: "Плагин в Claude Code", code: INSTALL, note: `Плагин спросит адрес Atlas — ${origin} — и ключ.` },
    {
      title: "Роль сессии",
      code: "/atlas:coordinator LF\n/atlas:executor LF-42\n/atlas:reviewer LF-42",
      note: "Первое сообщение исполнителю: «Ты исполнитель задачи LF-42 в Atlas. Начни с /atlas:executor LF-42.»",
    },
  ];
}

/** Колонка текста лендинга: ширина ограничена, поля растут на широком экране. */
function Wrap({ children, gap = 6 }: { children: ReactNode; gap?: 4 | 6 | 8 | 10 }) {
  const isNarrow = useMediaQuery("(max-width: 767px)");
  return (
    <Center axis="horizontal" paddingInline={isNarrow ? 4 : 8}>
      <VStack gap={gap} width="100%" maxWidth={1176}>
        {children}
      </VStack>
    </Center>
  );
}

/** Две колонки на широком экране, одна на узком. */
function Pair({ start, end, endWidth, align = "start" }: { start: ReactNode; end: ReactNode; endWidth: number; align?: "start" | "center" | "end" }) {
  const isNarrow = useMediaQuery("(max-width: 959px)");
  if (isNarrow) {
    return (
      <VStack gap={6}>
        {start}
        {end}
      </VStack>
    );
  }
  return (
    <HStack gap={10} vAlign={align}>
      <StackItem size="fill">{start}</StackItem>
      <StackItem size="static">
        <VStack width={endWidth}>{end}</VStack>
      </StackItem>
    </HStack>
  );
}

/** Линия маршрута с четырьмя станциями над ролями. */
function RouteLine() {
  return (
    <svg viewBox="0 0 1000 34" width="100%" height="34" preserveAspectRatio="none" aria-hidden="true">
      <path d="M8 17H992" stroke="var(--color-text-primary)" strokeWidth="2.4" />
      <path d="M8 17H992" stroke="var(--color-background-body)" strokeWidth="0.9" strokeDasharray="10 8" />
      <g fill="var(--color-background-body)" stroke="var(--color-text-primary)" strokeWidth="2">
        <circle cx="8" cy="17" r="7" />
        <circle cx="336" cy="17" r="7" />
        <circle cx="664" cy="17" r="7" />
        <circle cx="992" cy="17" r="7" />
      </g>
    </svg>
  );
}

function Hero({ canRegister }: { canRegister: boolean }) {
  return (
    <Wrap>
      <Pair
        endWidth={460}
        align="end"
        start={
          <Heading level={1} type="display-1" textWrap="balance">
            Карта проекта, которую ведут агенты
          </Heading>
        }
        end={
          <VStack gap={4}>
            <Text size="lg">Задачи, решения, отложенное и документы приходят из сессий Claude Code по MCP.</Text>
            <CodeBlock code={INSTALL} hasLanguageLabel={false} width="100%" size="sm" />
            <HStack gap={4} vAlign="center" wrap="wrap">
              {canRegister && <Button variant="primary" label="Зарегистрироваться" href={REGISTER} />}
              <Link href="#connect">Как подключить</Link>
            </HStack>
          </VStack>
        }
      />
    </Wrap>
  );
}

function BoardStrip() {
  return (
    <Section variant="map" padding={0} dividers={["top", "bottom"]} aria-label="Доска задач проекта, пример">
      <VStack paddingBlock={8}>
        <Wrap gap={4}>
          <BoardColumns columns={EXAMPLE} />
          <Text size="sm" color="secondary">
            Пример доски по заданиям Looma Float. Выкаченная задача ждёт приёмки на стенде, заблокированная ждёт решения владельца.
          </Text>
        </Wrap>
      </VStack>
    </Section>
  );
}

function Roles() {
  const isNarrow = useMediaQuery("(max-width: 959px)");
  return (
    <Wrap>
      <VStack gap={3} id="roles">
        <Heading level={2} type="display-2">
          Задачу ведут четыре роли
        </Heading>
        <Text color="secondary">Права проверяет сервер, а не инструкция в скилле: роль задаётся при старте сессии.</Text>
      </VStack>
      <VStack gap={4}>
        {!isNarrow && <RouteLine />}
        <Grid columns={isNarrow ? 1 : 4} gap={6}>
          {ROLES.map(([role, text]) => (
            <VStack key={role} gap={2}>
              <Heading level={3}>{role}</Heading>
              <Text>{text}</Text>
            </VStack>
          ))}
        </Grid>
      </VStack>
      <Card variant="green" padding={6}>
        <HStack gap={4} vAlign="center">
          <Icon icon={RoundGlyph} color="warning" size="lg" />
          <Text>
            Каждую находку разбирает координатор. Её исправляют в следующем круге, превращают в решение, отложенное, урок или
            новую задачу со ссылкой на источник, или отклоняют с причиной.
          </Text>
        </HStack>
      </Card>
    </Wrap>
  );
}

function Decisions() {
  return (
    <Wrap>
      <Pair
        endWidth={620}
        start={
          <VStack gap={4} id="decisions">
            <Heading level={2} type="display-2">
              Решение записывается словами владельца
            </Heading>
            <Text>
              Координатор фиксирует ответ с дословной цитатой и датой. Недавно принятые решения владелец видит отдельно и может
              проверить, что записано.
            </Text>
            <Text color="secondary">Принятое не переписывается. Пересмотр — новое решение со ссылкой на прежнее.</Text>
          </VStack>
        }
        end={
          <VStack gap={4}>
            <Card variant="water" padding={5}>
              <VStack gap={2}>
                <HStack gap={2} vAlign="center">
                  <StatusGlyph value="proposed" />
                  <Text type="ref">LF-D-14</Text>
                  <Text size="sm" color="secondary">
                    предложено, ждёт LF-51
                  </Text>
                </HStack>
                <Heading level={3}>Уступают ли место ручные развёртывания без сервиса</Heading>
                <Text size="sm" color="secondary">
                  По умолчанию: никогда не уступают
                </Text>
              </VStack>
            </Card>
            <Card variant="green" padding={6}>
              <VStack gap={3}>
                <HStack gap={2} vAlign="center">
                  <StatusGlyph value="accepted" />
                  <Text type="ref">LF-D-1</Text>
                  <Text size="sm">принято 02.12</Text>
                </HStack>
                <Text type="quote" size="3xl">
                  «Одни веса — одна модель»
                </Text>
                <Text size="sm" color="success">
                  Зафиксировал координатор, со слов владельца. Пример.
                </Text>
              </VStack>
            </Card>
          </VStack>
        }
      />
    </Wrap>
  );
}

function Commits() {
  return (
    <Wrap>
      <Pair
        endWidth={420}
        align="center"
        start={
          <CodeBlock
            code={COMMIT}
            title="commit 504bdc7"
            hasLanguageLabel={false}
            hasCopyButton={false}
            highlightLines={[8]}
            size="sm"
            width="100%"
          />
        }
        end={
          <VStack gap={4} id="git">
            <Heading level={2} type="display-2">
              Коммит привязывается по строке Atlas-Task
            </Heading>
            <Text>
              Сервер получает от GitHub вебхук push и находит в сообщении коммита номер задачи. Коммиты без этой строки попадают в
              сводку координатора.
            </Text>
            <Text color="secondary">Когда все коммиты задачи вошли в выкатку на стенд, задача переходит в «выкачена».</Text>
          </VStack>
        }
      />
    </Wrap>
  );
}

function Context() {
  const mark = (value: string) => <Text weight="bold">{value}</Text>;
  return (
    <Wrap>
      <VStack gap={3}>
        <Heading level={2} type="display-2">
          Контекст собирает сервер
        </Heading>
        <Text>
          При старте сессия получает пакет под свою роль и задачу. По умолчанию пакет — до 30 000 символов. Сверх них сервер
          сокращает справку, уроки и разделы для чтения; правила, бриф, решения и открытые находки остаются целиком.
        </Text>
      </VStack>
      <VStack isScrollable>
        <Table
          data={PACKS}
          idKey="what"
          density="spacious"
          columns={[
            { key: "what", header: "В пакете", width: proportional(4) },
            { key: "coordinator", header: "Координатор", width: proportional(1), renderCell: (p: Pack) => mark(p.coordinator) },
            { key: "executor", header: "Исполнитель", width: proportional(1), renderCell: (p: Pack) => mark(p.executor) },
            { key: "reviewer", header: "Проверяющий", width: proportional(1), renderCell: (p: Pack) => mark(p.reviewer) },
          ]}
        />
      </VStack>
    </Wrap>
  );
}

function Connect({ canRegister }: { canRegister: boolean }) {
  return (
    <Section variant="map" padding={0} paddingBlock={10} dividers={["top"]}>
      <Wrap>
        <Pair
          endWidth={640}
          start={
            <VStack gap={4} id="connect">
              <Heading level={2} type="display-2">
                Подключение
              </Heading>
              <Card padding={4}>
                <Text>
                  {canRegister
                    ? "Аккаунт, проекты, участники и ключи заводятся здесь, в вебе."
                    : "Аккаунт на этом сервере заводит администратор."}{" "}
                  Плагин хранит ключ как секрет, в файлы проекта он не попадает. Свой Atlas ставится на ваш сервер через Docker
                  Compose из репозитория.
                </Text>
              </Card>
            </VStack>
          }
          end={
            <VStack as="ol" gap={4} aria-label="Шаги подключения">
              {steps(canRegister).map((step, index) => (
                <VStack as="li" key={step.title}>
                  <Card variant="ink" padding={5}>
                    <VStack gap={3}>
                      <HStack gap={3} vAlign="center">
                        <Text type="ref" color="accent" size="2xl">
                          {index + 1}
                        </Text>
                        <Heading level={3}>{step.title}</Heading>
                      </HStack>
                      {step.code && <CodeBlock code={step.code} hasLanguageLabel={false} width="100%" size="sm" />}
                      <Text size="sm" color="secondary">
                        {step.note}
                      </Text>
                    </VStack>
                  </Card>
                </VStack>
              ))}
            </VStack>
          }
        />
      </Wrap>
    </Section>
  );
}

function Footer({ canRegister }: { canRegister: boolean }) {
  return (
    <VStack as="footer">
      <Divider variant="strong" />
      <VStack paddingBlock={8}>
        <Wrap>
          <HStack gap={6} vAlign="center" wrap="wrap">
            <HStack gap={2} vAlign="center">
              <Icon icon={MarkGlyph} size="md" />
              <Text type="ref" size="lg">
                Atlas
              </Text>
            </HStack>
            <StackItem size="fill">
              <HStack gap={6} hAlign="end" wrap="wrap">
                <Link href="https://github.com/gihpee/atlas">Исходники на GitHub</Link>
                {canRegister && <Link href={REGISTER}>Регистрация</Link>}
                <Link href={LOGIN}>Войти</Link>
              </HStack>
            </StackItem>
          </HStack>
        </Wrap>
      </VStack>
    </VStack>
  );
}

export function Landing() {
  const auth = useLoad(() => api.auth(), []);
  const canRegister = auth.data?.signup === "open";
  return (
    <AppShell
      height="auto"
      variant="section"
      topNav={
        <TopNav
          label="Разделы страницы"
          heading={<Brand />}
          startContent={
            <>
              <TopNavItem label="Как устроено" href="#roles" />
              <TopNavItem label="Решения" href="#decisions" />
              <TopNavItem label="Коммиты" href="#git" />
              <TopNavItem label="Подключение" href="#connect" />
            </>
          }
          endContent={
            <HStack gap={2} vAlign="center">
              {canRegister && <Button variant="primary" label="Регистрация" href={REGISTER} />}
              <Button label="Войти" href={LOGIN} />
            </HStack>
          }
        />
      }
    >
      <VStack gap={10} paddingBlockStart={10}>
        <Hero canRegister={canRegister} />
        <BoardStrip />
        <Roles />
        <Decisions />
        <Commits />
        <Context />
        <VStack>
          <Connect canRegister={canRegister} />
          <Footer canRegister={canRegister} />
        </VStack>
      </VStack>
    </AppShell>
  );
}
