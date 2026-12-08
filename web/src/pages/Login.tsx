import { type FormEvent, useState } from "react";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Center } from "@astryxdesign/core/Center";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { Icon } from "@astryxdesign/core/Icon";
import { Link } from "@astryxdesign/core/Link";
import { Text } from "@astryxdesign/core/Text";
import { TextInput } from "@astryxdesign/core/TextInput";
import { VStack } from "@astryxdesign/core/VStack";
import { api } from "../api/client";
import { errorText } from "../components/common";
import { MarkGlyph } from "../components/glyphs";

export function Login({ onDone }: { onDone: () => void }) {
  const [key, setKey] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!key.trim() || busy) return;
    setBusy(true);
    setError(undefined);
    try {
      await api.login(key.trim());
      onDone();
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Center role="main" axis="both" padding={6} minHeight="100dvh">
      <VStack gap={4} width="100%" maxWidth={400}>
        <Card padding={8} width="100%">
          <VStack as="form" gap={4} onSubmit={submit}>
            <HStack gap={2} vAlign="center">
              <Icon icon={MarkGlyph} color="accent" size="lg" />
              <Heading level={1}>Atlas</Heading>
            </HStack>
            <TextInput
              label="Ключ доступа"
              type="password"
              autoComplete="off"
              size="lg"
              value={key}
              onChange={setKey}
              hasAutoFocus
              status={error ? { type: "error", message: error } : undefined}
            />
            <Button type="submit" variant="primary" size="lg" label="Войти" isLoading={busy} isDisabled={!key.trim()} />
            <Text color="secondary" size="sm">
              {error ? "Потерянный ключ заменяет atlas reissue-key" : "Ключ выдаёт команда atlas add-human"}
            </Text>
          </VStack>
        </Card>
        <Link href="#/" color="secondary">
          Что такое Atlas
        </Link>
      </VStack>
    </Center>
  );
}
