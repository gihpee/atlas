// Аккаунт: ключи для Claude Code, пароль, выход на всех устройствах (DESIGN.md, разделы 14.2 и 14.3).
import { type FormEvent, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { CodeBlock } from "@astryxdesign/core/CodeBlock";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { List, ListItem } from "@astryxdesign/core/List";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { VStack } from "@astryxdesign/core/VStack";
import { api, type Schemas } from "../api/client";
import { Empty, formatTime, Show } from "../components/common";
import { ActionError, ConfirmButton, useAction } from "../components/forms";
import { useLoad } from "../load";

export const INSTALL = "/plugin install atlas --marketplace gihpee/atlas";

/** Адрес этого Atlas для настроек плагина. */
export function serviceUrl(): string {
  return window.location.origin;
}

/** Только что выпущенный ключ: показывается один раз, с тем, куда его вписать. */
function FreshKey({ created, onClose }: { created: Schemas["NewKey"]; onClose: () => void }) {
  return (
    <Card variant="green" padding={5}>
      <VStack gap={3}>
        <Heading level={3}>Ключ «{created.key.name}»</Heading>
        <Text>Ключ показывается один раз. Скопируйте его в плагин сейчас: потом останется только имя.</Text>
        <CodeBlock code={created.secret} hasLanguageLabel={false} width="100%" size="sm" isWrapped />
        <Text size="sm" color="secondary">
          В Claude Code: {INSTALL}. Плагин спросит адрес Atlas — {serviceUrl()} — и этот ключ.
        </Text>
        <HStack>
          <Button label="Ключ сохранён" onClick={onClose} />
        </HStack>
      </VStack>
    </Card>
  );
}

function Keys() {
  const keys = useLoad(() => api.keys(), []);
  const [name, setName] = useState("");
  const [created, setCreated] = useState<Schemas["NewKey"]>();
  const issue = useAction();
  const revoke = useAction();

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!name.trim()) return;
    void issue.run(async () => {
      setCreated(await api.newKey(name.trim()));
      setName("");
      keys.reload();
    });
  }

  return (
    <VStack gap={4}>
      <Heading level={2}>Ключи для Claude Code</Heading>
      <Text color="secondary">
        Ключ нужен плагину Atlas в Claude Code и действует во всех ваших проектах. В веб он не пускает. Ключ на каждую машину:
        потерянный отзывается, не трогая остальные.
      </Text>
      {created && <FreshKey created={created} onClose={() => setCreated(undefined)} />}
      <HStack as="form" gap={2} vAlign="end" wrap="wrap" onSubmit={submit}>
        <TextInput label="Имя ключа" placeholder="ноутбук" value={name} onChange={setName} width={280} />
        <Button type="submit" variant="primary" label="Выпустить ключ" isLoading={issue.busy} isDisabled={!name.trim()} />
      </HStack>
      <ActionError error={issue.error} />
      <ActionError error={revoke.error} />
      <Show loaded={keys}>
        {(list) =>
          list.length ? (
            <List hasDividers aria-label="Действующие ключи">
              {list.map((key) => (
                <ListItem
                  key={key.id}
                  label={key.name}
                  description={
                    <Text size="sm" color="secondary">
                      выпущен {formatTime(key.created_at)}
                      {key.last_used_at ? `, последний раз ${formatTime(key.last_used_at)}` : ", ещё не использовался"}
                    </Text>
                  }
                  endContent={
                    <ConfirmButton
                      label="Отозвать"
                      confirmLabel="Точно отозвать"
                      onConfirm={() => revoke.run(async () => {
                        await api.revokeKey(key.id);
                        keys.reload();
                      })}
                    />
                  }
                />
              ))}
            </List>
          ) : (
            <Empty title="Действующих ключей нет." hint="Выпустите ключ для машины, на которой работает Claude Code." />
          )
        }
      </Show>
    </VStack>
  );
}

function Password() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [isDone, setDone] = useState(false);
  const change = useAction();

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!current || !next) return;
    void change.run(async () => {
      await api.password(current, next);
      setCurrent("");
      setNext("");
      setDone(true);
    });
  }

  return (
    <VStack as="form" gap={4} onSubmit={submit} maxWidth={420}>
      <Heading level={2}>Пароль</Heading>
      <TextInput label="Текущий пароль" type="password" autoComplete="current-password" value={current} onChange={setCurrent} />
      <TextInput
        label="Новый пароль"
        type="password"
        autoComplete="new-password"
        description="От 8 символов. Остальные веб-сессии закроются."
        value={next}
        onChange={(value) => {
          setNext(value);
          setDone(false);
        }}
      />
      <ActionError error={change.error} />
      {isDone && <Banner status="success" title="Пароль сменён, остальные веб-сессии закрыты." />}
      <HStack>
        <Button type="submit" label="Сменить пароль" isLoading={change.busy} isDisabled={!current || !next} />
      </HStack>
    </VStack>
  );
}

export function AccountPage({ me, onLogout }: { me: Schemas["Me"]; onLogout: () => void }) {
  const everywhere = useAction();
  return (
    <VStack gap={10} maxWidth={760}>
      <VStack gap={2}>
        <Heading level={1}>Аккаунт</Heading>
        <Text color="secondary">Вы вошли как {me.human}.</Text>
      </VStack>
      <Keys />
      <Password />
      <VStack gap={4}>
        <Heading level={2}>Веб-сессии</Heading>
        <Text color="secondary">Закрывает вход на всех устройствах, включая это. Ключи для Claude Code продолжают работать.</Text>
        <ActionError error={everywhere.error} />
        <HStack>
          <Button
            variant="destructive"
            label="Выйти на всех устройствах"
            isLoading={everywhere.busy}
            onClick={() =>
              everywhere.run(async () => {
                await api.logoutAll();
                window.location.hash = "#/";
                onLogout();
              })
            }
          />
        </HStack>
      </VStack>
    </VStack>
  );
}
