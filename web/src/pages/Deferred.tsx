import { useState } from "react";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { api, type Schemas } from "../api/client";
import { Empty, Show, Status } from "../components/common";
import { Markdown } from "../components/Markdown";
import { useLoad } from "../load";

const KIND: Record<string, string> = {
  deferred: "Отложено",
  debt: "Временный обход",
  rejected: "Отвергнуто",
  waiting: "Ждёт условия",
};

type Item = Schemas["DeferredView"];

function DeferredItem({ item }: { item: Item }) {
  const isClosed = item.status !== "open";
  return (
    <Card
      variant={item.kind === "debt" ? "blocked" : item.kind === "rejected" || isClosed ? "transparent" : "task"}
      padding={5}
    >
      <VStack as="article" gap={3} aria-label={item.ref}>
        <HStack gap={2} vAlign="center" wrap="wrap">
          <Text type="ref" color="accent">
            {item.ref}
          </Text>
          <Heading level={2}>{item.title}</Heading>
        </HStack>
        <HStack gap={3} wrap="wrap" vAlign="center">
          <Text size="sm" color={item.kind === "debt" ? "warning" : "secondary"}>
            {KIND[item.kind] ?? item.kind}
          </Text>
          <Status value={item.status} />
        </HStack>
        <MetadataList label={{ position: "start", width: 180 }}>
          {item.now && <MetadataListItem label="Сейчас">{item.now}</MetadataListItem>}
          {item.concern && (
            <MetadataListItem label="Суть">
              <Markdown text={item.concern} />
            </MetadataListItem>
          )}
          {item.why_not_now && <MetadataListItem label="Почему не сейчас">{item.why_not_now}</MetadataListItem>}
          <MetadataListItem label="Когда вернуться">
            <Text weight="bold" color="accent">
              {item.return_when}
            </Text>
          </MetadataListItem>
          {item.resolution && <MetadataListItem label="Итог">{item.resolution}</MetadataListItem>}
        </MetadataList>
      </VStack>
    </Card>
  );
}

export function DeferredPage({ project }: { project: string }) {
  const items = useLoad(() => api.deferred(project), [project]);
  const [kind, setKind] = useState("all");
  return (
    <VStack gap={6} maxWidth={960}>
      <Heading level={1}>Отложенное</Heading>
      <Show loaded={items}>
        {(list) => {
          if (!list.length) {
            return (
              <Empty
                title="Отложенного нет."
                hint="Сюда попадает то, что решили не делать сейчас, с условием, когда вернуться."
              />
            );
          }
          const kinds = Object.keys(KIND).filter((k) => list.some((item) => item.kind === k));
          const shown = kind === "all" ? list : list.filter((item) => item.kind === kind);
          return (
            <VStack gap={4}>
              {kinds.length > 1 && (
                <SegmentedControl label="Вид" value={kind} onChange={setKind}>
                  <SegmentedControlItem value="all" label={`Все ${list.length}`} />
                  {kinds.map((k) => (
                    <SegmentedControlItem
                      key={k}
                      value={k}
                      label={`${KIND[k]} ${list.filter((item) => item.kind === k).length}`}
                    />
                  ))}
                </SegmentedControl>
              )}
              {shown.map((item) => (
                <DeferredItem key={item.ref} item={item} />
              ))}
            </VStack>
          );
        }}
      </Show>
    </VStack>
  );
}
