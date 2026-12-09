// Проекты человека и новый проект (DESIGN.md, раздел 14.4).
import { type FormEvent, useState } from "react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { List, ListItem } from "@astryxdesign/core/List";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { VStack } from "@astryxdesign/core/VStack";
import { api, type Schemas } from "../api/client";
import { ActionError, useAction } from "../components/forms";
import { href } from "../router";
import { ROLE_TEXT } from "./Login";

function NewProject({ isFirst, onCreated }: { isFirst: boolean; onCreated: () => void }) {
  const [key, setKey] = useState("");
  const [name, setName] = useState("");
  const create = useAction();

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!key.trim() || !name.trim()) return;
    void create.run(async () => {
      const project = await api.newProject(key.trim().toUpperCase(), name.trim());
      onCreated();
      window.location.hash = href({ page: "settings", project: project.key });
    });
  }

  return (
    <Card padding={6} variant={isFirst ? "green" : "transparent"}>
      <VStack as="form" gap={4} onSubmit={submit}>
        <Heading level={2}>{isFirst ? "Первый проект" : "Новый проект"}</Heading>
        {isFirst && (
          <Text>
            Проект — это доска задач, решения и документы одного продукта. Вы станете его владельцем и позовёте команду ссылкой.
            Если вас уже позвали, откройте ссылку-приглашение.
          </Text>
        )}
        <HStack gap={3} wrap="wrap" vAlign="start">
          <TextInput
            label="Ключ"
            description="2–10 заглавных букв и цифр: стоит в номерах задач, LF-42."
            value={key}
            onChange={(value) => setKey(value.toUpperCase())}
            width={200}
          />
          <TextInput label="Название" placeholder="Looma Float" value={name} onChange={setName} width={320} />
        </HStack>
        <ActionError error={create.error} />
        <HStack>
          <Button
            type="submit"
            variant="primary"
            label="Завести проект"
            isLoading={create.busy}
            isDisabled={!key.trim() || !name.trim()}
          />
        </HStack>
      </VStack>
    </Card>
  );
}

export function ProjectsPage({ me, onChange }: { me: Schemas["Me"]; onChange: () => void }) {
  return (
    <VStack gap={8} maxWidth={760}>
      <Heading level={1}>Проекты</Heading>
      {me.projects.length > 0 && (
        <List hasDividers aria-label="Мои проекты">
          {me.projects.map((p) => (
            <ListItem
              key={p.key}
              href={href({ page: "board", project: p.key })}
              label={p.name}
              startContent={<Text type="ref">{p.key}</Text>}
              endContent={
                <Text size="sm" color="secondary">
                  {ROLE_TEXT[p.role]}
                </Text>
              }
            />
          ))}
        </List>
      )}
      <NewProject isFirst={me.projects.length === 0} onCreated={onChange} />
    </VStack>
  );
}
