import { useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { useMediaQuery } from "@astryxdesign/core/hooks";
import { MetadataList, MetadataListItem } from "@astryxdesign/core/MetadataList";
import { Section } from "@astryxdesign/core/Section";
import { StackItem } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { VStack } from "@astryxdesign/core/VStack";
import { api, type Decision } from "../api/client";
import { Empty, errorText, formatDate, Ref, Show, Status, StatusGlyph } from "../components/common";
import { Markdown } from "../components/Markdown";
import { DECISIONS_CHANGED, useLoad } from "../load";

const number = (ref: string) => Number(ref.split("-").pop());

/** Сколько дней решение считается недавно принятым. */
const RECENT_DAYS = 7;

function isRecent(decision: Decision): boolean {
  if (decision.status !== "accepted" || !decision.resolved_at) return false;
  return Date.now() - new Date(decision.resolved_at).getTime() < RECENT_DAYS * 24 * 3600 * 1000;
}

/** Цитата владельца: единственное место, где интерфейс пишет курсивом. */
function Quote({ text }: { text: string }) {
  return <Text type="quote">«{text}»</Text>;
}

function Answer({ project, decision, onDone }: { project: string; decision: Decision; onDone: () => void }) {
  const [choice, setChoice] = useState("");
  const [error, setError] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const fallback = decision.choice ?? decision.default_choice;

  async function resolve(outcome: "accept" | "reject") {
    setBusy(true);
    setError(undefined);
    try {
      await api.resolve(project, number(decision.ref), {
        outcome,
        choice: choice.trim() || null,
        base_version: decision.version,
      });
      window.dispatchEvent(new Event(DECISIONS_CHANGED));
      onDone();
    } catch (failure) {
      setError(failure);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section variant="muted" padding={5}>
      <VStack gap={4}>
        <MetadataList label={{ position: "top" }}>
          {decision.choice && (
            <MetadataListItem label="Предлагается">
              <Text weight="bold">{decision.choice}</Text>
            </MetadataListItem>
          )}
          {decision.default_choice && <MetadataListItem label="По умолчанию">{decision.default_choice}</MetadataListItem>}
          {decision.waiting_tasks.length > 0 && (
            <MetadataListItem label="Ждут">
              <HStack gap={2} wrap="wrap">
                {decision.waiting_tasks.map((ref) => (
                  <Ref key={ref} project={project} value={ref} />
                ))}
              </HStack>
            </MetadataListItem>
          )}
        </MetadataList>
        <TextInput
          label="Другой выбор"
          placeholder={fallback ? `вместо «${fallback}»` : "ваш выбор"}
          value={choice}
          onChange={setChoice}
        />
        <HStack gap={2} wrap="wrap">
          <Button
            variant="primary"
            label="Принять"
            isLoading={busy}
            isDisabled={!fallback && !choice.trim()}
            onClick={() => resolve("accept")}
          />
          <Button label="Отклонить" isDisabled={busy} onClick={() => resolve("reject")} />
        </HStack>
        {error !== undefined && (
          <Banner
            status="error"
            title={errorText(error, decision.ref)}
            endContent={<Button size="sm" label="Обновить решение" onClick={onDone} />}
          />
        )}
        <Text size="sm" color="secondary">
          Ответ запишется от вашего имени с датой. Принятое не переписывается: пересмотр — новое решение.
        </Text>
      </VStack>
    </Section>
  );
}

function Proposed({
  project,
  decision,
  canDecide,
  onDone,
}: {
  project: string;
  decision: Decision;
  canDecide: boolean;
  onDone: () => void;
}) {
  const isNarrow = useMediaQuery("(max-width: 1023px)");
  const question = (
    <VStack gap={3}>
      <HStack gap={2} vAlign="center" wrap="wrap">
        <StatusGlyph value="proposed" />
        <Text type="ref" color="accent">
          {decision.ref}
        </Text>
        <Text size="sm" color="secondary">
          предложил {decision.proposed_by}, {formatDate(decision.created_at)}
        </Text>
      </HStack>
      <Heading level={3}>{decision.title}</Heading>
      <Markdown text={decision.question} />
      {decision.options.length > 0 && (
        <VStack gap={2}>
          {decision.options.map((option) => (
            <Card key={option.text} variant={option.text === decision.choice ? "water" : "transparent"} padding={3}>
              <VStack gap={1}>
                <Text hasStrikethrough={Boolean(option.rejected_because)}>{option.text}</Text>
                {option.rejected_because && (
                  <Text size="sm" color="secondary">
                    Отказ: {option.rejected_because}
                  </Text>
                )}
              </VStack>
            </Card>
          ))}
        </VStack>
      )}
    </VStack>
  );
  const answer = canDecide ? (
    <Answer project={project} decision={decision} onDone={onDone} />
  ) : (
    <Section variant="muted" padding={5}>
      <Text color="secondary">Решение фиксирует владелец проекта.</Text>
    </Section>
  );
  return (
    <Card padding={6} variant="task">
      <VStack as="article" aria-label={decision.ref}>
        {isNarrow ? (
          <VStack gap={6}>
            {question}
            {answer}
          </VStack>
        ) : (
          <HStack gap={8} vAlign="start">
            <StackItem size="fill">{question}</StackItem>
            <VStack width={360}>{answer}</VStack>
          </HStack>
        )}
      </VStack>
    </Card>
  );
}

function Resolved({ project, decision, isRecent }: { project: string; decision: Decision; isRecent?: boolean }) {
  const meta = (
    <Text size="sm" color="secondary">
      {decision.resolved_by} {formatDate(decision.resolved_at)}
      {decision.superseded_by && <>, заменено {decision.superseded_by}</>}
    </Text>
  );
  if (isRecent) {
    return (
      <VStack as="li">
        <Card variant="green" padding={5}>
          <VStack gap={2}>
            <HStack gap={2} vAlign="center" wrap="wrap">
              <StatusGlyph value="accepted" />
              <Ref project={project} value={decision.ref} />
              <Text>{decision.title}</Text>
            </HStack>
            {decision.quote ? <Quote text={decision.quote} /> : null}
            {decision.choice && <Text weight="bold">{decision.choice}</Text>}
            {meta}
          </VStack>
        </Card>
      </VStack>
    );
  }
  const isGone = decision.status !== "accepted";
  return (
    <HStack as="li" gap={3} vAlign="start" wrap="wrap" paddingBlock={2}>
      <Status value={decision.status} />
      <Ref project={project} value={decision.ref} />
      <VStack gap={1}>
        <Text hasStrikethrough={decision.status === "superseded"} color={isGone ? "secondary" : "primary"}>
          {decision.title}
          {decision.choice && (
            <>
              : <Text weight="bold">{decision.choice}</Text>
            </>
          )}
        </Text>
        {decision.quote && <Quote text={decision.quote} />}
        {meta}
      </VStack>
    </HStack>
  );
}

/** `canDecide` — человек владелец проекта: участник видит очередь, но не отвечает. */
export function DecisionsPage({ project, canDecide = true }: { project: string; canDecide?: boolean }) {
  const proposed = useLoad(() => api.decisions(project, ["proposed"]), [project]);
  const resolved = useLoad(() => api.decisions(project, ["accepted", "rejected", "superseded"]), [project]);
  const reload = () => {
    proposed.reload();
    resolved.reload();
  };
  return (
    <VStack gap={10}>
      <VStack gap={4}>
        <HStack gap={2} vAlign="center">
          <Heading level={1}>Ждут ответа</Heading>
          {proposed.data && proposed.data.length > 0 && <Text color="secondary">{proposed.data.length}</Text>}
        </HStack>
        <Show loaded={proposed}>
          {(items) =>
            items.length ? (
              <VStack gap={6}>
                {items.map((d) => (
                  <Proposed key={d.ref} project={project} decision={d} canDecide={canDecide} onDone={reload} />
                ))}
              </VStack>
            ) : (
              <Empty
                title="Предложенных решений нет."
                hint="Вопросы сюда пишут координатор и исполнители, когда без владельца не обойтись."
              />
            )
          }
        </Show>
      </VStack>
      <Show loaded={resolved}>
        {(items) => {
          const sorted = [...items].sort((a, b) => (b.resolved_at ?? "").localeCompare(a.resolved_at ?? ""));
          const recent = sorted.filter(isRecent);
          const rest = sorted.filter((d) => !isRecent(d));
          return (
            <VStack gap={10}>
              {recent.length > 0 && (
                <VStack gap={4}>
                  <Heading level={2}>Недавно принятые</Heading>
                  <Text color="secondary">Проверьте, что записано с ваших слов.</Text>
                  <VStack as="ul" gap={3} maxWidth={760} className="resolved">
                    {recent.map((d) => (
                      <Resolved key={d.ref} project={project} decision={d} isRecent />
                    ))}
                  </VStack>
                </VStack>
              )}
              {(rest.length > 0 || recent.length === 0) && (
              <VStack gap={4}>
                <Heading level={2}>Зафиксированные</Heading>
                {rest.length ? (
                  <VStack as="ul" gap={1} className="resolved">
                    {rest.map((d) => (
                      <Resolved key={d.ref} project={project} decision={d} />
                    ))}
                  </VStack>
                ) : (
                  <Empty title="Зафиксированных решений нет." />
                )}
              </VStack>
              )}
            </VStack>
          );
        }}
      </Show>
    </VStack>
  );
}
