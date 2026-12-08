import { useState } from "react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { useMediaQuery } from "@astryxdesign/core/hooks";
import { List, ListItem } from "@astryxdesign/core/List";
import { Divider } from "@astryxdesign/core/Divider";
import { StackItem } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";
import { api, type Schemas } from "../api/client";
import { Empty, formatDate, formatTime, Ref, Show } from "../components/common";
import { Markdown } from "../components/Markdown";
import { useLoad } from "../load";
import { href } from "../router";

const KINDS: [string, string][] = [
  ["rule", "Правила"],
  ["concept", "Концепция"],
  ["reference", "Справка"],
  ["lesson", "Уроки"],
];

const KIND_TEXT = Object.fromEntries(KINDS.map(([kind, title]) => [kind, title.toLowerCase()]));

/** Документы проекта по видам. */
function DocsList({ project, docs, current }: { project: string; docs: Schemas["DocSummary"][]; current?: string }) {
  return (
    <VStack as="nav" gap={6} aria-label="Документы проекта">
      {KINDS.map(([kind, title]) => {
        const list = docs.filter((d) => d.kind === kind);
        return list.length ? (
          <List key={kind} header={<Heading level={2}>{title}</Heading>} density="compact" edge="flush">
            {list.map((d) => (
              <ListItem
                key={d.ref}
                href={href({ page: "doc", project, slug: d.ref })}
                isSelected={d.ref === current}
                label={d.title}
                description={current ? undefined : `${d.ref}, разделов ${d.sections}, ${formatDate(d.updated_at)}`}
              />
            ))}
          </List>
        ) : null;
      })}
    </VStack>
  );
}

export function DocsPage({ project }: { project: string }) {
  const docs = useLoad(() => api.docs(project), [project]);
  return (
    <VStack gap={6} maxWidth={760}>
      <Heading level={1}>Документы</Heading>
      <Show loaded={docs}>
        {(items) =>
          items.length ? (
            <DocsList project={project} docs={items} />
          ) : (
            <Empty title="Документов нет." hint="Правила, концепцию и справку записывает координатор." />
          )
        }
      </Show>
    </VStack>
  );
}

function History({ project, slug, section }: { project: string; slug: string; section: string }) {
  const versions = useLoad(() => api.history(project, slug, section), [project, slug, section]);
  return (
    <Show loaded={versions}>
      {(items) => (
        <VStack as="ol" gap={4} aria-label="История раздела">
          {[...items].reverse().map((v, index) => (
            <VStack as="li" key={v.version}>
              <Card variant={index === 0 ? "water" : "transparent"} padding={4}>
                <VStack gap={2}>
                  <HStack gap={2} wrap="wrap" vAlign="center">
                    <Text type="ref">v{v.version}</Text>
                    <Text size="sm" color="secondary">
                      {formatTime(v.at)}, {v.human}
                    </Text>
                    {v.basis && (
                      <Text size="sm" color="secondary">
                        основание <Ref project={project} value={v.basis} />
                      </Text>
                    )}
                  </HStack>
                  <Markdown text={v.body} />
                </VStack>
              </Card>
            </VStack>
          ))}
        </VStack>
      )}
    </Show>
  );
}

function DocSection({ project, slug, section }: { project: string; slug: string; section: Schemas["SectionView"] }) {
  const [open, setOpen] = useState(false);
  const id = section.ref.split("#")[1];
  return (
    <VStack as="section" gap={6} id={id}>
      <VStack gap={3}>
        <Heading level={2}>{section.heading}</Heading>
        <HStack gap={3} wrap="wrap" vAlign="center">
          <Text size="sm" color="secondary">
            {section.ref}, v{section.version}, {formatDate(section.updated_at)}
          </Text>
          {section.basis && (
            <Text size="sm" color="secondary">
              основание <Ref project={project} value={section.basis} />
            </Text>
          )}
          <Button
            variant="ghost"
            size="sm"
            label={open ? "скрыть историю" : "история"}
            onClick={() => setOpen(!open)}
          />
        </HStack>
        {open ? <History project={project} slug={slug} section={id} /> : <Markdown text={section.body} />}
      </VStack>
      <Divider />
    </VStack>
  );
}

export function DocPage({ project, slug }: { project: string; slug: string }) {
  const doc = useLoad(() => api.doc(project, slug), [project, slug]);
  const docs = useLoad(() => api.docs(project), [project]);
  const isNarrow = useMediaQuery("(max-width: 1023px)");
  const page = (
    <Show loaded={doc}>
      {(data) => (
        <VStack as="article" gap={6} maxWidth={760}>
          <VStack gap={2}>
            <Heading level={1}>{data.title}</Heading>
            <Text color="secondary">
              {data.ref}, {KIND_TEXT[data.kind] ?? data.kind}, версия {data.version}
              {data.areas.length > 0 && <>, {data.areas.join(", ")}</>}
            </Text>
          </VStack>
          {data.sections.map((section) => (
            <DocSection key={section.ref} project={project} slug={slug} section={section} />
          ))}
        </VStack>
      )}
    </Show>
  );
  if (isNarrow || !docs.data) return page;
  return (
    <HStack gap={10} vAlign="start">
      <VStack width={260}>
        <DocsList project={project} docs={docs.data} current={slug} />
      </VStack>
      <StackItem size="fill">{page}</StackItem>
    </HStack>
  );
}
