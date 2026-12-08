import type { ReactNode } from "react";
import { BreadcrumbItem, Breadcrumbs } from "@astryxdesign/core/Breadcrumbs";
import { Collapsible } from "@astryxdesign/core/Collapsible";
import { Divider } from "@astryxdesign/core/Divider";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { useMediaQuery } from "@astryxdesign/core/hooks";
import { Icon } from "@astryxdesign/core/Icon";
import { Link } from "@astryxdesign/core/Link";
import { List, ListItem } from "@astryxdesign/core/List";
import { StackItem } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { api, type Schemas } from "../api/client";
import { Blocked, formatDate, formatTime, Ref, Round, Show, Status, StatusGlyph } from "../components/common";
import { AcceptedGlyph, ReadyGlyph, RoundGlyph } from "../components/glyphs";
import { Markdown } from "../components/Markdown";
import { author, eventText } from "../events";
import { useLoad } from "../load";
import { href } from "../router";

type Task = Schemas["TaskView"];
type Review = Task["reviews"][number];

const BRIEF: [keyof Task, string][] = [
  ["goal", "Цель"],
  ["terms", "Термины"],
  ["current_state", "Что есть сейчас"],
  ["drafts", "Черновики"],
  ["work", "Что сделать"],
  ["out_of_scope", "Не входит"],
  ["checks", "Проверка до сдачи"],
  ["acceptance", "Приёмка"],
];

/** Кругов, которые показаны раскрытыми; более ранние свёрнуты. */
const OPEN_ROUNDS = 2;

function verdictText(review: Review) {
  return `Ревью ${review.kind === "code" ? "кода" : "приёмки"}: ${review.verdict === "accept" ? "принять" : "доработать"}`;
}

/** Блок страницы с заголовком второго уровня. */
function Part({ title, aside, children }: { title: ReactNode; aside?: ReactNode; children: ReactNode }) {
  return (
    <VStack as="section" gap={3}>
      <HStack gap={2} vAlign="center" wrap="wrap">
        <Heading level={2}>{title}</Heading>
        {aside}
      </HStack>
      {children}
    </VStack>
  );
}

/** Маршрут задачи по кругам: возвраты на доработку — волна рельефа, приёмка — знак пункта. */
function RoundRoute({ task }: { task: Task }) {
  const rounds = Array.from({ length: task.round }, (_, i) => i + 1);
  if (task.round < 2 && task.status !== "accepted") return null;
  return (
    <HStack gap={1} vAlign="start" wrap="wrap" aria-label="Круги задачи" role="img">
      {rounds.map((round) => {
        const isLast = round === task.round;
        const review = [...task.reviews].reverse().find((r) => r.round === round);
        return (
          <HStack key={round} gap={1} vAlign="start">
            <VStack gap={0.5} hAlign="center">
              <Icon
                icon={isLast && task.status === "accepted" ? AcceptedGlyph : ReadyGlyph}
                color={isLast && task.status === "accepted" ? "success" : "primary"}
                size="md"
              />
              <Text size="sm" color="secondary">
                {round}
              </Text>
              {review && (
                <Text size="sm" color={review.verdict === "accept" ? "success" : "warning"}>
                  {review.verdict === "accept" ? "принята" : "доработать"}
                </Text>
              )}
            </VStack>
            {!isLast && <Icon icon={RoundGlyph} color="warning" size="md" />}
          </HStack>
        );
      })}
    </HStack>
  );
}

function RoundBody({ task, round }: { task: Task; round: number }) {
  return (
    <VStack gap={4}>
      {task.reports
        .filter((r) => r.round === round)
        .map((report) => (
          <VStack key={report.created_at} gap={2}>
            <HStack gap={2} vAlign="center" wrap="wrap">
              <Heading level={4}>Отчёт</Heading>
              <Text size="sm" color="secondary">
                {formatTime(report.created_at)}
              </Text>
            </HStack>
            <Markdown text={report.done} />
            {report.not_done && (
              <>
                <Heading level={5}>Не сделано</Heading>
                <Markdown text={report.not_done} />
              </>
            )}
            <Heading level={5}>Проверки</Heading>
            <Markdown text={report.checks} />
          </VStack>
        ))}
      {task.reviews
        .filter((r) => r.round === round)
        .map((review) => (
          <VStack key={review.created_at} gap={2}>
            <HStack gap={2} vAlign="center">
              <StatusGlyph value={review.verdict === "accept" ? "accepted" : "open"} />
              <Heading level={4}>{verdictText(review)}</Heading>
            </HStack>
            <Markdown text={review.summary} />
            {review.fix_plan && (
              <>
                <Heading level={5}>План исправлений</Heading>
                <Markdown text={review.fix_plan} />
              </>
            )}
          </VStack>
        ))}
    </VStack>
  );
}

function Rounds({ task }: { task: Task }) {
  const rounds = [...new Set([...task.reports.map((r) => r.round), ...task.reviews.map((r) => r.round)])].sort((a, b) => a - b);
  if (!rounds.length) return null;
  const firstOpen = rounds.length - OPEN_ROUNDS;
  return (
    <Part title="Круги">
      <VStack gap={4}>
        {rounds.map((round, index) => {
          if (index < firstOpen) {
            const review = [...task.reviews].reverse().find((r) => r.round === round);
            return (
              <Collapsible
                key={round}
                defaultIsOpen={false}
                chevronPosition="start"
                trigger={
                  <HStack gap={2} vAlign="center">
                    <Text weight="bold">Круг {round}</Text>
                    {review && (
                      <Text size="sm" color={review.verdict === "accept" ? "success" : "warning"}>
                        {review.verdict === "accept" ? "принять" : "доработать"}
                      </Text>
                    )}
                  </HStack>
                }
              >
                <RoundBody task={task} round={round} />
              </Collapsible>
            );
          }
          return (
            <VStack key={round} gap={3}>
              <Divider />
              <Heading level={3}>Круг {round}</Heading>
              <RoundBody task={task} round={round} />
            </VStack>
          );
        })}
      </VStack>
    </Part>
  );
}

function Main({ project, task }: { project: string; task: Task }) {
  return (
    <VStack gap={8}>
      {task.read.length > 0 && (
        <Part title="Что прочитать">
          <List listStyle="disc">
            {task.read.map((item) => (
              <ListItem
                key={item.ref}
                label={
                  <>
                    <Ref project={project} value={item.ref} />
                    {item.note && <Text color="secondary"> {item.note}</Text>}
                  </>
                }
              />
            ))}
          </List>
        </Part>
      )}
      {BRIEF.map(([field, title]) =>
        task[field] ? (
          <Part
            key={field}
            title={title}
            aside={
              field === "current_state" && task.current_state_as_of ? (
                <Text color="secondary">на {formatDate(task.current_state_as_of)}</Text>
              ) : undefined
            }
          >
            <Markdown text={String(task[field])} />
          </Part>
        ) : null,
      )}
      {task.steps.length > 0 && (
        <Part title="Шаги">
          <List hasDividers density="compact">
            {task.steps.map((step) => (
              <ListItem
                key={step.number}
                align="first-line"
                startContent={<Text type="ref" color="secondary">{step.number}</Text>}
                label={step.title}
                description={
                  step.note || step.decisions.length ? (
                    <VStack gap={1}>
                      {step.decisions.map((d) => (
                        <Text key={d} size="sm" color="secondary">
                          ждёт <Ref project={project} value={d} />
                        </Text>
                      ))}
                      {step.note && (
                        <Text size="sm" color="secondary">
                          {step.note}
                        </Text>
                      )}
                    </VStack>
                  ) : undefined
                }
                endContent={<Status value={step.status} />}
              />
            ))}
          </List>
        </Part>
      )}
      {(task.depends_on.length > 0 || task.grants.length > 0) && (
        <Part title="Связи">
          {task.depends_on.length > 0 && (
            <HStack gap={2} wrap="wrap">
              <Text color="secondary">Зависит от</Text>
              {task.depends_on.map((ref) => (
                <Ref key={ref} project={project} value={ref} />
              ))}
            </HStack>
          )}
          {task.grants.length > 0 && (
            <Text>
              <Text color="secondary">Право править: </Text>
              {task.grants.join(", ")}
            </Text>
          )}
        </Part>
      )}
      <Rounds task={task} />
    </VStack>
  );
}

function Aside({ project, page }: { project: string; page: Schemas["TaskPage"] }) {
  const { task, commits, events } = page;
  return (
    <VStack gap={8}>
      {task.decisions.length > 0 && (
        <Part title="Решения" aside={<Text color="secondary">{task.decisions.length}</Text>}>
          <List density="compact">
            {task.decisions.map((d) => (
              <ListItem
                key={d.ref}
                startContent={<StatusGlyph value={d.status} />}
                label={
                  <>
                    <Ref project={project} value={d.ref} /> {d.title}
                  </>
                }
              />
            ))}
          </List>
        </Part>
      )}
      {commits.length > 0 && (
        <Part title="Коммиты" aside={<Text color="secondary">{commits.length}</Text>}>
          <List density="compact">
            {commits.map((c) => (
              <ListItem
                key={c.sha}
                label={
                  c.url ? (
                    <Link href={c.url} type="code">
                      {c.repo}@{c.sha.slice(0, 7)}
                    </Link>
                  ) : (
                    <Text type="code">
                      {c.repo}@{c.sha.slice(0, 7)}
                    </Text>
                  )
                }
                description={
                  <VStack gap={0.5}>
                    <Text size="sm">{c.subject}</Text>
                    {c.envs.length > 0 && (
                      <Text size="sm" color="secondary">
                        выкачен: {c.envs.join(", ")}
                      </Text>
                    )}
                  </VStack>
                }
              />
            ))}
          </List>
        </Part>
      )}
      {task.findings.length > 0 && (
        <Part title="Находки" aside={<Text color="secondary">{task.findings.length}</Text>}>
          <List density="compact" hasDividers>
            {task.findings.map((f) => (
              <ListItem
                key={f.ref}
                align="first-line"
                label={
                  <HStack gap={2} wrap="wrap" vAlign="center">
                    <Text type="ref">{f.ref}</Text>
                    <Status value={f.status} />
                    <Text size="sm" color="secondary">
                      {f.kind}
                      {f.severity && `, ${f.severity}`}, круг {f.round}
                    </Text>
                  </HStack>
                }
                description={
                  <VStack gap={0.5}>
                    <Text>{f.text}</Text>
                    {f.resolution && (
                      <Text size="sm" color="secondary">
                        {f.resolution}
                      </Text>
                    )}
                  </VStack>
                }
              />
            ))}
          </List>
        </Part>
      )}
      <Part title="Лента">
        <List density="compact">
          {events.map((event) => (
            <ListItem
              key={event.id}
              label={<Text>{eventText(event)}</Text>}
              description={
                <Text size="sm" color="secondary">
                  {formatTime(event.at)}, {author(event)}
                </Text>
              }
            />
          ))}
        </List>
      </Part>
    </VStack>
  );
}

export function TaskPage({ project, number }: { project: string; number: number }) {
  const page = useLoad(() => api.task(project, number), [project, number]);
  const isNarrow = useMediaQuery("(max-width: 1023px)");
  return (
    <Show loaded={page}>
      {(data) => {
        const { task } = data;
        const main = <Main project={project} task={task} />;
        const aside = <Aside project={project} page={data} />;
        return (
          <VStack as="article" gap={6}>
            <Breadcrumbs>
              <BreadcrumbItem href={href({ page: "board", project })}>Доска</BreadcrumbItem>
              <BreadcrumbItem isCurrent>{task.ref}</BreadcrumbItem>
            </Breadcrumbs>
            <VStack gap={6}>
              <VStack gap={3}>
                <Heading level={1}>
                  <Text type="inherit" color="accent">
                    {task.ref}
                  </Text>{" "}
                  {task.title}
                </Heading>
                <HStack gap={4} wrap="wrap" vAlign="center">
                  <Status value={task.status} />
                  {task.round > 1 && <Round value={task.round} />}
                  <Text size="sm" color="secondary">
                    версия брифа {task.version}
                  </Text>
                  {task.areas.length > 0 && (
                    <Text size="sm" color="secondary">
                      {task.areas.join(", ")}
                    </Text>
                  )}
                </HStack>
                {task.blocked.map((reason) => (
                  <Blocked key={reason} reason={reason} />
                ))}
                <RoundRoute task={task} />
              </VStack>
              <Divider />
            </VStack>
            {isNarrow ? (
              <VStack gap={8}>
                {main}
                {aside}
              </VStack>
            ) : (
              <HStack gap={10} vAlign="start">
                <StackItem size="fill">{main}</StackItem>
                <VStack width={360}>{aside}</VStack>
              </HStack>
            )}
          </VStack>
        );
      }}
    </Show>
  );
}
