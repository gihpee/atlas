import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { useMediaQuery } from "@astryxdesign/core/hooks";
import { List, ListItem } from "@astryxdesign/core/List";
import { StackItem } from "@astryxdesign/core/Stack";
import { Tab, TabList } from "@astryxdesign/core/TabList";
import { Table, TableBody, TableCell, TableRow } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { api, type Schemas } from "../api/client";
import { Empty, formatClock, formatDate, Ref, Show } from "../components/common";
import { author, eventText } from "../events";
import { useLoad } from "../load";
import { href } from "../router";

const MONTHS = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"];

function monthName(month: string): string {
  const [year, number] = month.split("-");
  return `${MONTHS[Number(number) - 1] ?? number} ${year}`;
}

/** События месяца по дням, новые сверху. */
function Month({ project, month }: { project: string; month: string }) {
  const events = useLoad(() => api.journal(project, month), [project, month]);
  const isNarrow = useMediaQuery("(max-width: 767px)");
  return (
    <Show loaded={events}>
      {(items) => {
        const days = new Map<string, Schemas["EventView"][]>();
        for (const event of [...items].reverse()) {
          const day = formatDate(event.at);
          days.set(day, [...(days.get(day) ?? []), event]);
        }
        if (!days.size) return <Empty title="Событий за месяц нет." />;
        return (
          <VStack gap={6}>
            {[...days].map(([day, list]) => (
              <VStack key={day} gap={2}>
                <Heading level={2}>{day}</Heading>
                <Table density="compact" verticalAlign="top">
                  <TableBody>
                    {list.map((event) => (
                      <TableRow key={event.id}>
                        <TableCell>
                          <Text color="secondary" hasTabularNumbers>
                            {formatClock(event.at)}
                          </Text>
                        </TableCell>
                        <TableCell>
                          <Ref project={project} value={event.entity} />
                        </TableCell>
                        {isNarrow ? (
                          <TableCell>
                            <VStack gap={1}>
                              <Text>{eventText(event)}</Text>
                              <Text size="sm" color="secondary">
                                {author(event)}
                              </Text>
                            </VStack>
                          </TableCell>
                        ) : (
                          <>
                            <TableCell>{eventText(event)}</TableCell>
                            <TableCell>
                              <Text color="secondary">{author(event)}</Text>
                            </TableCell>
                          </>
                        )}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </VStack>
            ))}
          </VStack>
        );
      }}
    </Show>
  );
}

export function JournalPage({ project, month }: { project: string; month?: string }) {
  const months = useLoad(() => api.months(project), [project]);
  const isNarrow = useMediaQuery("(max-width: 1023px)");
  return (
    <VStack gap={6}>
      <Heading level={1}>Журнал</Heading>
      <Show loaded={months}>
        {(items) => {
          const current = month ?? items[0]?.month;
          if (!current) return <Empty title="Событий нет." hint="Сюда попадает каждое изменение задач, решений и документов." />;
          const content = <Month project={project} month={current} />;
          if (isNarrow) {
            return (
              <VStack gap={4}>
                <TabList value={current} onChange={() => undefined} overflow="scroll" hasDivider>
                  {items.map((m) => (
                    <Tab
                      key={m.month}
                      value={m.month}
                      label={monthName(m.month)}
                      href={href({ page: "journal", project, month: m.month })}
                      endContent={<Text color="secondary">{m.events}</Text>}
                    />
                  ))}
                </TabList>
                {content}
              </VStack>
            );
          }
          return (
            <HStack gap={10} vAlign="start">
              <VStack as="nav" width={220} aria-label="Месяцы">
                <List density="compact" edge="flush">
                  {items.map((m) => (
                    <ListItem
                      key={m.month}
                      href={href({ page: "journal", project, month: m.month })}
                      isSelected={m.month === current}
                      label={monthName(m.month)}
                      endContent={<Text color="secondary">{m.events}</Text>}
                    />
                  ))}
                </List>
              </VStack>
              <StackItem size="fill">{content}</StackItem>
            </HStack>
          );
        }}
      </Show>
    </VStack>
  );
}
