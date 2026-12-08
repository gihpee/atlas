import { useState } from "react";
import { Card } from "@astryxdesign/core/Card";
import { Grid } from "@astryxdesign/core/Grid";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { useMediaQuery } from "@astryxdesign/core/hooks";
import { Link } from "@astryxdesign/core/Link";
import { Section } from "@astryxdesign/core/Section";
import { Tab, TabList } from "@astryxdesign/core/TabList";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { api, type TaskCard } from "../api/client";
import { Blocked, Empty, Round, Show, StatusGlyph } from "../components/common";
import { useLoad } from "../load";
import { href } from "../router";

export const COLUMNS = [
  ["ready", "Готова"],
  ["in_progress", "В работе"],
  ["submitted", "Сдана"],
  ["deployed", "Выкачена"],
  ["accepted", "Принята"],
] as const;

export type Columns = Partial<Record<(typeof COLUMNS)[number][0], TaskCard[]>>;

/** Карточка задачи. Без проекта — пример на лендинге, без ссылки. */
export function TaskCardView({ project, card, isDraft }: { project?: string; card: TaskCard; isDraft?: boolean }) {
  const number = Number(card.ref.split("-").pop());
  const variant = isDraft ? "draft" : card.blocked.length ? "blocked" : "task";
  return (
    <Card variant={variant} padding={3} width="100%">
      <VStack gap={1}>
        <HStack hAlign="between" vAlign="center" gap={2}>
          <Text type="ref" color="accent">
            {card.ref}
          </Text>
          {card.round > 1 && <Round value={card.round} />}
        </HStack>
        {project ? (
          <Link href={href({ page: "task", project, number })} color="primary">
            {card.title}
          </Link>
        ) : (
          <Text>{card.title}</Text>
        )}
        {card.areas.length > 0 && (
          <Text size="sm" color="secondary">
            {card.areas.join(", ")}
          </Text>
        )}
        {card.blocked.map((reason) => (
          <Blocked key={reason} reason={reason} />
        ))}
      </VStack>
    </Card>
  );
}

function Column({ project, status, title, cards }: { project?: string; status: string; title: string; cards: TaskCard[] }) {
  return (
    <Section
      variant={status === "accepted" ? "forest" : "transparent"}
      padding={3}
      minHeight={280}
      aria-label={title}
      role="region"
    >
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" gap={2}>
          <HStack gap={1} vAlign="center">
            <StatusGlyph value={status} />
            <Heading level={2}>{title}</Heading>
          </HStack>
          <Text color="secondary">{cards.length}</Text>
        </HStack>
        {cards.map((card) => (
          <TaskCardView key={card.ref} project={project} card={card} />
        ))}
      </VStack>
    </Section>
  );
}

/** Пять колонок статусов на листе карты. Уже 1024 пикселей — одна колонка и вкладки статусов. */
export function BoardColumns({ project, columns }: { project?: string; columns: Columns }) {
  const isNarrow = useMediaQuery("(max-width: 1023px)");
  const [picked, setCurrent] = useState<string>();
  const current = picked ?? (COLUMNS.find(([key]) => columns[key]?.length) ?? COLUMNS[0])[0];
  if (isNarrow) {
    const [status, title] = COLUMNS.find(([key]) => key === current) ?? COLUMNS[0];
    return (
      <VStack gap={3}>
        <TabList value={current} onChange={setCurrent} overflow="scroll" hasDivider>
          {COLUMNS.map(([key, name]) => (
            <Tab key={key} value={key} label={name} endContent={<Text color="secondary">{columns[key]?.length ?? 0}</Text>} />
          ))}
        </TabList>
        <Column project={project} status={status} title={title} cards={columns[status] ?? []} />
      </VStack>
    );
  }
  return (
    <Grid columns={5} gap={4}>
      {COLUMNS.map(([status, title]) => (
        <Column key={status} project={project} status={status} title={title} cards={columns[status] ?? []} />
      ))}
    </Grid>
  );
}

export function BoardPage({ project }: { project: string }) {
  const board = useLoad(() => api.board(project), [project]);
  return (
    <VStack gap={6}>
      <VStack gap={2}>
        <Heading level={1}>Доска</Heading>
        <HStack gap={4} wrap="wrap">
          <Blocked reason="заблокирована: ждёт решения или другой задачи" />
          <Round value={2} />
          <Text size="sm" color="secondary">
            и дальше: задачу возвращали на доработку
          </Text>
        </HStack>
      </VStack>
      <Show loaded={board}>
        {(data) => (
          <>
            {/* Лист выходит за поля страницы на их ширину (так делает Section в Astryx). Внутренний отступ 3 плюс отступ
                колонки 3 ставят названия колонок ровно под заголовок. Колонки — тоже Section, им нужен родитель с нулевым padding. */}
            <Section variant="map" padding={0} dividers={["top", "bottom"]}>
              <VStack paddingInline={3} paddingBlock={6}>
                <BoardColumns project={project} columns={data.columns as Columns} />
              </VStack>
            </Section>
            {!Object.values(data.columns).some((cards) => cards?.length) && !data.drafts.length && (
              <Empty title="Задач нет." hint="Задачи заводит координатор в сессии Claude Code: /atlas:coordinator." />
            )}
            {(
              [
                ["Черновики", data.drafts, true],
                ["Отменённые", data.cancelled, false],
              ] as const
            ).map(([title, cards, isDraft]) =>
              cards.length ? (
                <VStack key={title} gap={3}>
                  <HStack gap={2} vAlign="center">
                    <StatusGlyph value={isDraft ? "draft" : "cancelled"} />
                    <Heading level={2}>{title}</Heading>
                    <Text color="secondary">{cards.length}</Text>
                  </HStack>
                  <Grid columns={{ minWidth: 240, max: 5 }} gap={4}>
                    {cards.map((card) => (
                      <TaskCardView key={card.ref} project={project} card={card} isDraft={isDraft} />
                    ))}
                  </Grid>
                </VStack>
              ) : null,
            )}
          </>
        )}
      </Show>
    </VStack>
  );
}
