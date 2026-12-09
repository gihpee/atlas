// Настройки проекта: участники, приглашения, области кода, репозитории (DESIGN.md, раздел 14.4).
import { type FormEvent, useState } from "react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { CodeBlock } from "@astryxdesign/core/CodeBlock";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { List, ListItem } from "@astryxdesign/core/List";
import { Selector } from "@astryxdesign/core/Selector";
import { Text } from "@astryxdesign/core/Text";
import { TextArea } from "@astryxdesign/core/TextArea";
import { TextInput } from "@astryxdesign/core/TextInput";
import { VStack } from "@astryxdesign/core/VStack";
import { api, type Role, type Schemas } from "../api/client";
import { Empty, formatDate, Show } from "../components/common";
import { ActionError, ConfirmButton, useAction } from "../components/forms";
import { useLoad } from "../load";
import { href } from "../router";
import { ROLE_TEXT } from "./Login";

type Settings = Schemas["ProjectSettings"];

const ROLES = [
  { value: "member", label: "участник" },
  { value: "owner", label: "владелец" },
];

function Members({ settings, me, onChange, onLeft }: { settings: Settings; me: string; onChange: () => void; onLeft: () => void }) {
  const action = useAction();
  const isOwner = settings.role === "owner";
  return (
    <VStack gap={4}>
      <Heading level={2}>Участники</Heading>
      <Text color="secondary">
        Владелец фиксирует решения и меняет настройки. Участник читает проект и работает в нём сессиями Claude Code.
      </Text>
      <ActionError error={action.error} />
      <List hasDividers aria-label="Участники">
        {settings.members.map((member) => {
          const isMe = member.name === me;
          return (
            <ListItem
              key={member.name}
              label={isMe ? `${member.name} (вы)` : member.name}
              description={
                <Text size="sm" color="secondary">
                  {ROLE_TEXT[member.role]}, с {formatDate(member.added_at)}
                </Text>
              }
              endContent={
                <HStack gap={2} vAlign="center">
                  {isOwner && (
                    <Selector
                      label={`Роль ${member.name}`}
                      isLabelHidden
                      size="sm"
                      options={ROLES}
                      value={member.role}
                      onChange={(role) =>
                        role &&
                        role !== member.role &&
                        action.run(async () => {
                          await api.setRole(settings.key, member.name, role as Role);
                          onChange();
                        })
                      }
                    />
                  )}
                  {(isOwner || isMe) && (
                    <ConfirmButton
                      label={isMe ? "Выйти" : "Убрать"}
                      confirmLabel={isMe ? "Точно выйти" : "Точно убрать"}
                      onConfirm={() =>
                        action.run(async () => {
                          await api.removeMember(settings.key, member.name);
                          if (isMe) onLeft();
                          else onChange();
                        })
                      }
                    />
                  )}
                </HStack>
              }
            />
          );
        })}
      </List>
    </VStack>
  );
}

function Invites({ settings, onChange }: { settings: Settings; onChange: () => void }) {
  const [role, setRole] = useState<Role>("member");
  const [link, setLink] = useState<string>();
  const action = useAction();
  return (
    <VStack gap={4}>
      <Heading level={2}>Приглашения</Heading>
      <Text color="secondary">
        Ссылка действует 7 дней и принимается один раз. Тот, кого зовут, регистрируется по ней или входит в свой аккаунт.
      </Text>
      <HStack gap={2} vAlign="end" wrap="wrap">
        <Selector label="Роль" options={ROLES} value={role} onChange={(value) => value && setRole(value as Role)} />
        <Button
          variant="primary"
          label="Создать ссылку"
          isLoading={action.busy}
          onClick={() =>
            action.run(async () => {
              const created = await api.newInvite(settings.key, role);
              setLink(`${window.location.origin}/${href({ page: "invite", token: created.token })}`);
              onChange();
            })
          }
        />
      </HStack>
      <ActionError error={action.error} />
      {link && (
        <Card variant="green" padding={5}>
          <VStack gap={3}>
            <Text>Ссылка показывается один раз: отправьте её тому, кого зовёте.</Text>
            <CodeBlock code={link} hasLanguageLabel={false} width="100%" size="sm" isWrapped />
          </VStack>
        </Card>
      )}
      {settings.invites.length > 0 && (
        <List hasDividers aria-label="Неиспользованные приглашения">
          {settings.invites.map((invite) => (
            <ListItem
              key={invite.id}
              label={`Ссылка, роль — ${ROLE_TEXT[invite.role]}`}
              description={
                <Text size="sm" color="secondary">
                  создал {invite.created_by} {formatDate(invite.created_at)}, действует до {formatDate(invite.expires_at)}
                </Text>
              }
              endContent={
                <ConfirmButton
                  label="Отозвать"
                  confirmLabel="Точно отозвать"
                  onConfirm={() =>
                    action.run(async () => {
                      await api.revokeInvite(settings.key, invite.id);
                      onChange();
                    })
                  }
                />
              }
            />
          ))}
        </List>
      )}
    </VStack>
  );
}

function AreaForm({ settings, initial, onSaved }: { settings: Settings; initial?: Schemas["AreaView"]; onSaved: () => void }) {
  const [name, setName] = useState(initial?.name ?? "");
  const [paths, setPaths] = useState(initial?.paths.join("\n") ?? "");
  const [repo, setRepo] = useState<string | null>(initial?.repo ?? null);
  const action = useAction();

  function submit(event?: FormEvent) {
    event?.preventDefault();
    void action.run(async () => {
      await api.saveArea(settings.key, name.trim(), { repo, paths: paths.split("\n").map((p) => p.trim()).filter(Boolean) });
      setName("");
      setPaths("");
      setRepo(null);
      onSaved();
    });
  }

  return (
    <VStack as="form" gap={3} onSubmit={submit} maxWidth={520}>
      <TextInput label="Имя области" placeholder="orchestrator" value={name} onChange={setName} isReadOnly={Boolean(initial)} />
      <TextArea label="Пути" description="По одному на строку, например orchestrator/**." value={paths} onChange={setPaths} rows={3} />
      {settings.repos.length > 0 && (
        <Selector
          label="Репозиторий"
          isOptional
          hasClear
          options={settings.repos.map((r) => r.name)}
          value={repo}
          onChange={setRepo}
        />
      )}
      <ActionError error={action.error} />
      <HStack>
        <Button type="submit" label="Сохранить область" isLoading={action.busy} isDisabled={!name.trim() || !paths.trim()} />
      </HStack>
    </VStack>
  );
}

function Areas({ settings, onChange }: { settings: Settings; onChange: () => void }) {
  const isOwner = settings.role === "owner";
  const [editing, setEditing] = useState<string>();
  const action = useAction();
  const edited = settings.areas.find((area) => area.name === editing);
  return (
    <VStack gap={4}>
      <Heading level={2}>Области кода</Heading>
      <Text color="secondary">
        По областям сервер подбирает уроки в контекст и предупреждает о задачах, которые параллельно меняют одно место.
      </Text>
      <ActionError error={action.error} />
      {settings.areas.length ? (
        <List hasDividers aria-label="Области кода">
          {settings.areas.map((area) => (
            <ListItem
              key={area.name}
              label={area.name}
              description={
                <Text type="ref" size="sm" color="secondary">
                  {area.paths.join(", ")}
                  {area.repo ? ` (${area.repo})` : ""}
                </Text>
              }
              endContent={
                isOwner && (
                  <HStack gap={2}>
                    <Button size="sm" variant="ghost" label="Изменить" onClick={() => setEditing(area.name)} />
                    <ConfirmButton
                      label="Удалить"
                      confirmLabel="Точно удалить"
                      onConfirm={() =>
                        action.run(async () => {
                          await api.removeArea(settings.key, area.name);
                          onChange();
                        })
                      }
                    />
                  </HStack>
                )
              }
            />
          ))}
        </List>
      ) : (
        <Empty title="Областей кода нет." hint={isOwner ? "Добавьте первую: имя и пути в репозитории." : undefined} />
      )}
      {isOwner && (
        <AreaForm
          key={edited?.name ?? "new"}
          settings={settings}
          initial={edited}
          onSaved={() => {
            setEditing(undefined);
            onChange();
          }}
        />
      )}
    </VStack>
  );
}

function Repos({ settings }: { settings: Settings }) {
  return (
    <VStack gap={4}>
      <Heading level={2}>Репозитории</Heading>
      {settings.repos.length ? (
        <List hasDividers aria-label="Репозитории">
          {settings.repos.map((repo) => (
            <ListItem key={repo.name} label={repo.name} description={`${repo.url}, ветка ${repo.default_branch}`} />
          ))}
        </List>
      ) : (
        <Empty
          title="Репозиториев нет."
          hint="Связь с GitHub для проектов из веба появится позже. На своём сервере репозиторий добавляет команда atlas add-repo."
        />
      )}
    </VStack>
  );
}

export function SettingsPage({ project, me, onLeft }: { project: string; me: string; onLeft: () => void }) {
  const settings = useLoad(() => api.settings(project), [project]);
  return (
    <VStack gap={10} maxWidth={860}>
      <Show loaded={settings}>
        {(data) => (
          <>
            <VStack gap={2}>
              <Heading level={1}>Настройки проекта</Heading>
              <Text color="secondary">
                {data.key} «{data.name}», вы — {ROLE_TEXT[data.role]}.
              </Text>
            </VStack>
            <Members
              settings={data}
              me={me}
              onChange={settings.reload}
              onLeft={() => {
                window.location.hash = href({ page: "projects" });
                onLeft();
              }}
            />
            {data.role === "owner" && <Invites settings={data} onChange={settings.reload} />}
            <Areas settings={data} onChange={settings.reload} />
            <Repos settings={data} />
          </>
        )}
      </Show>
    </VStack>
  );
}
