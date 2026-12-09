// Вход, регистрация и приглашение до входа (DESIGN.md, раздел 14.1).
import { type FormEvent, type ReactNode, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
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
import { api, type Schemas } from "../api/client";
import { errorText, Show } from "../components/common";
import { MarkGlyph } from "../components/glyphs";
import { useLoad } from "../load";
import { href } from "../router";

type Mode = "login" | "register";

export const ROLE_TEXT: Record<string, string> = { owner: "владелец", member: "участник" };

/** Карточка формы по центру страницы со знаком сервиса. */
export function AuthFrame({ children, footer }: { children: ReactNode; footer?: ReactNode }) {
  return (
    <Center role="main" axis="both" padding={6} minHeight="100dvh">
      <VStack gap={4} width="100%" maxWidth={420}>
        <Card padding={8} width="100%">
          <VStack gap={4}>
            <HStack gap={2} vAlign="center">
              <Icon icon={MarkGlyph} color="accent" size="lg" />
              <Heading level={1}>Atlas</Heading>
            </HStack>
            {children}
          </VStack>
        </Card>
        {footer ?? (
          <Link href="#/" color="secondary">
            Что такое Atlas
          </Link>
        )}
      </VStack>
    </Center>
  );
}

/** Имя и пароль: вход или регистрация. `invite` — токен приглашения при регистрации. */
function Credentials({ mode, invite, onDone }: { mode: Mode; invite?: string; onDone: () => void }) {
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const isRegister = mode === "register";

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!name.trim() || !password || busy) return;
    setBusy(true);
    setError(undefined);
    try {
      if (isRegister) await api.register({ name: name.trim(), password, invite: invite ?? null });
      else await api.login(name.trim(), password);
      onDone();
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <VStack as="form" gap={4} onSubmit={submit}>
      <TextInput
        label="Имя"
        autoComplete="username"
        size="lg"
        value={name}
        onChange={setName}
        hasAutoFocus
        description={isRegister ? "Строчные латинские буквы, цифры, «-» и «_»." : undefined}
      />
      <TextInput
        label="Пароль"
        type="password"
        autoComplete={isRegister ? "new-password" : "current-password"}
        size="lg"
        value={password}
        onChange={setPassword}
        description={isRegister ? "От 8 символов. Почты нет, поэтому восстановить пароль нельзя." : undefined}
      />
      {error && <Banner status="error" title={error} />}
      <Button
        type="submit"
        variant="primary"
        size="lg"
        label={isRegister ? "Зарегистрироваться" : "Войти"}
        isLoading={busy}
        isDisabled={!name.trim() || !password}
      />
    </VStack>
  );
}

export function Login({ onDone }: { onDone: () => void }) {
  const auth = useLoad(() => api.auth(), []);
  return (
    <AuthFrame>
      <Credentials mode="login" onDone={onDone} />
      {auth.data?.signup === "open" && (
        <Text size="sm" color="secondary">
          Нет аккаунта? <Link href={href({ page: "register" })}>Регистрация</Link>
        </Text>
      )}
    </AuthFrame>
  );
}

export function Register({ onDone }: { onDone: () => void }) {
  const auth = useLoad(() => api.auth(), []);
  const login = (
    <Text size="sm" color="secondary">
      Уже есть аккаунт? <Link href={href({ page: "login" })}>Войти</Link>
    </Text>
  );
  return (
    <AuthFrame>
      <Show loaded={auth}>
        {({ signup }) =>
          signup === "open" ? (
            <VStack gap={4}>
              <Heading level={2}>Регистрация</Heading>
              <Credentials mode="register" onDone={onDone} />
              {login}
            </VStack>
          ) : (
            <VStack gap={4}>
              <Text>
                {signup === "invite"
                  ? "Регистрация здесь только по приглашению: ссылку даёт владелец проекта."
                  : "Регистрация на этом сервере закрыта: аккаунт заводит администратор."}
              </Text>
              {login}
            </VStack>
          )
        }
      </Show>
    </AuthFrame>
  );
}

/** Куда зовёт приглашение: одной строкой. */
export function InviteLine({ invite }: { invite: Schemas["InvitePreview"] }) {
  return (
    <Text>
      {invite.invited_by} зовёт в проект <Text type="ref">{invite.project_key}</Text> «{invite.project_name}», роль —{" "}
      {ROLE_TEXT[invite.role]}.
    </Text>
  );
}

/** Приглашение до входа: регистрация с приглашением или вход, после которого приглашение принимается. */
export function InviteGate({ token, onDone }: { token: string; onDone: () => void }) {
  const invite = useLoad(() => api.previewInvite(token), [token]);
  const auth = useLoad(() => api.auth(), []);
  const [mode, setMode] = useState<Mode>("register");
  return (
    <AuthFrame>
      <Show loaded={invite}>
        {(data) => {
          const canRegister = auth.data !== undefined && auth.data.signup !== "off";
          const current = canRegister ? mode : "login";
          return (
            <VStack gap={4}>
              <InviteLine invite={data} />
              <Credentials
                key={current}
                mode={current}
                invite={token}
                onDone={() => {
                  // Регистрация с приглашением уже добавила в проект; после входа приглашение принимается отдельно.
                  if (current === "register") window.location.hash = href({ page: "board", project: data.project_key });
                  onDone();
                }}
              />
              {canRegister && (
                <Button
                  variant="ghost"
                  label={current === "register" ? "Уже есть аккаунт — войти" : "Нет аккаунта — зарегистрироваться"}
                  onClick={() => setMode(current === "register" ? "login" : "register")}
                />
              )}
            </VStack>
          );
        }}
      </Show>
    </AuthFrame>
  );
}

/** Приглашение после входа: принять и перейти в проект. */
export function AcceptInvite({ token, onDone }: { token: string; onDone: () => void }) {
  const invite = useLoad(() => api.previewInvite(token), [token]);
  const [error, setError] = useState<unknown>();
  const [busy, setBusy] = useState(false);

  async function accept() {
    setBusy(true);
    setError(undefined);
    try {
      const project = await api.acceptInvite(token);
      onDone();
      window.location.hash = href({ page: "board", project: project.key });
    } catch (failure) {
      setError(failure);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthFrame footer={<Link href={href({ page: "projects" })}>Мои проекты</Link>}>
      <Show loaded={invite}>
        {(data) => (
          <VStack gap={4}>
            <InviteLine invite={data} />
            {error !== undefined && <Banner status="error" title={errorText(error)} />}
            <Button variant="primary" size="lg" label="Принять приглашение" isLoading={busy} onClick={accept} />
          </VStack>
        )}
      </Show>
    </AuthFrame>
  );
}
