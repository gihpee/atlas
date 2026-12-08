import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { List, ListItem } from "@astryxdesign/core/List";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { api } from "../api/client";
import { Empty, Ref, Show, Status, STATUS_TEXT } from "../components/common";
import { useLoad } from "../load";

/** У документа и раздела вместо статуса — вид документа. */
const DOC_KIND: Record<string, string> = {
  rule: "правила",
  concept: "концепция",
  reference: "справка",
  lesson: "урок",
};

const KIND: Record<string, string> = {
  task: "задача",
  decision: "решение",
  doc: "документ",
  section: "раздел",
  deferred: "отложенное",
  finding: "находка",
};

/** Выдержка с совпадениями, выделенными **так**, без HTML. */
function Snippet({ text }: { text: string }) {
  return (
    <Text size="sm" color="secondary">
      {text.split("**").map((part, index) =>
        index % 2 ? (
          <Text key={index} type="mark" as="span">
            {part}
          </Text>
        ) : (
          part
        ),
      )}
    </Text>
  );
}

function plural(count: number): string {
  const tail = count % 10;
  const tens = count % 100;
  if (tail === 1 && tens !== 11) return "совпадение";
  if (tail >= 2 && tail <= 4 && (tens < 12 || tens > 14)) return "совпадения";
  return "совпадений";
}

export function SearchPage({ project, query }: { project: string; query: string }) {
  const hits = useLoad(() => (query ? api.search(project, query) : Promise.resolve([])), [project, query]);
  return (
    <VStack gap={6} maxWidth={860}>
      <Heading level={1}>{query ? `Поиск: ${query}` : "Поиск"}</Heading>
      <Show loaded={hits}>
        {(items) =>
          items.length ? (
            <VStack gap={3}>
              <Text color="secondary">
                {items.length} {plural(items.length)}
              </Text>
              <List hasDividers>
                {items.map((hit) => (
                  <ListItem
                    key={hit.ref}
                    align="first-line"
                    label={
                      <HStack gap={2} wrap="wrap" vAlign="center">
                        <Ref project={project} value={hit.ref} />
                        <Text>{hit.title}</Text>
                      </HStack>
                    }
                    description={<Snippet text={hit.snippet} />}
                    endContent={
                      <VStack gap={0.5} hAlign="end">
                        <Text size="sm" color="secondary">
                          {KIND[hit.kind] ?? hit.kind}
                        </Text>
                        {STATUS_TEXT[hit.status] ? (
                          <Status value={hit.status} />
                        ) : (
                          <Text size="sm" color="secondary">
                            {DOC_KIND[hit.status] ?? hit.status}
                          </Text>
                        )}
                      </VStack>
                    }
                  />
                ))}
              </List>
            </VStack>
          ) : (
            <Empty
              title="Ничего не найдено."
              hint={query ? "Поиск идёт по задачам, решениям, документам и отложенному." : "Введите слово в поле поиска."}
            />
          )
        }
      </Show>
    </VStack>
  );
}
