import type { ComponentType, ReactNode, SVGProps } from "react";
import { Button } from "@astryxdesign/core/Button";
import { Banner } from "@astryxdesign/core/Banner";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { HStack } from "@astryxdesign/core/HStack";
import { Icon } from "@astryxdesign/core/Icon";
import { Link } from "@astryxdesign/core/Link";
import { Spinner } from "@astryxdesign/core/Spinner";
import { Text } from "@astryxdesign/core/Text";
import { ApiError } from "../api/client";
import type { Loaded } from "../load";
import { refHref } from "../router";
import {
  AcceptedGlyph,
  BlockedGlyph,
  CancelledGlyph,
  DeployedGlyph,
  DraftGlyph,
  ProgressGlyph,
  ProposedGlyph,
  ReadyGlyph,
  RoundGlyph,
  SubmittedGlyph,
} from "./glyphs";

export const STATUS_TEXT: Record<string, string> = {
  draft: "черновик",
  ready: "готова",
  in_progress: "в работе",
  submitted: "сдана",
  deployed: "выкачена",
  accepted: "принята",
  cancelled: "отменена",
  proposed: "предложено",
  rejected: "отклонено",
  superseded: "заменено",
  open: "открыто",
  returned: "вернулось",
  closed: "закрыто",
  pending: "ждёт",
  done: "сделан",
  skipped: "пропущен",
  fixed: "исправлена",
  converted: "разобрана",
  dismissed: "отклонена",
};

type Tone = "primary" | "secondary" | "accent" | "success" | "warning" | "error";
type GlyphType = ComponentType<SVGProps<SVGSVGElement>>;

const STATUS_GLYPH: Record<string, [GlyphType, Tone]> = {
  draft: [DraftGlyph, "secondary"],
  ready: [ReadyGlyph, "primary"],
  in_progress: [ProgressGlyph, "accent"],
  submitted: [SubmittedGlyph, "accent"],
  deployed: [DeployedGlyph, "accent"],
  accepted: [AcceptedGlyph, "success"],
  cancelled: [CancelledGlyph, "secondary"],
  proposed: [ProposedGlyph, "accent"],
  rejected: [CancelledGlyph, "secondary"],
  superseded: [CancelledGlyph, "secondary"],
  open: [ReadyGlyph, "warning"],
  returned: [ProgressGlyph, "accent"],
  closed: [AcceptedGlyph, "secondary"],
  pending: [ReadyGlyph, "secondary"],
  done: [AcceptedGlyph, "success"],
  skipped: [CancelledGlyph, "secondary"],
  fixed: [AcceptedGlyph, "success"],
  converted: [AcceptedGlyph, "success"],
  dismissed: [CancelledGlyph, "secondary"],
};

/** Условный знак статуса без подписи. */
export function StatusGlyph({ value }: { value: string }) {
  const [glyph, tone] = STATUS_GLYPH[value] ?? [ReadyGlyph, "secondary"];
  return <Icon icon={glyph} color={tone} size="sm" />;
}

/** Статус: условный знак и слово. */
export function Status({ value }: { value: string }) {
  const [, tone] = STATUS_GLYPH[value] ?? [ReadyGlyph, "secondary"];
  return (
    <HStack as="span" gap={1} vAlign="center">
      <StatusGlyph value={value} />
      <Text size="sm" color={tone === "primary" || tone === "accent" ? "secondary" : tone}>
        {STATUS_TEXT[value] ?? value}
      </Text>
    </HStack>
  );
}

/** Круг доработки: со второго круга задачу возвращали. */
export function Round({ value }: { value: number }) {
  return (
    <HStack as="span" gap={1} vAlign="center">
      <Icon icon={RoundGlyph} color="warning" size="sm" />
      <Text size="sm" color="warning">
        круг {value}
      </Text>
    </HStack>
  );
}

/** Причина блокировки: шлагбаум и текст цветом дороги. */
export function Blocked({ reason }: { reason: string }) {
  return (
    <HStack gap={1} vAlign="start">
      <Icon icon={BlockedGlyph} color="error" size="sm" />
      <Text size="sm" color="error">
        {reason}
      </Text>
    </HStack>
  );
}

/** Номер сущности: ссылка, если её страница известна. */
export function Ref({ project, value }: { project: string; value: string }) {
  const link = refHref(project, value);
  return link ? (
    <Link href={link} type="ref">
      {value}
    </Link>
  ) : (
    <Text type="ref">{value}</Text>
  );
}

/** Текст ошибки для владельца. Конфликт версий сервер пишет для агента, здесь он свой. */
export function errorText(error: unknown, ref?: string): string {
  if (!(error instanceof ApiError)) return "Сервис недоступен.";
  if (error.code === "conflict") {
    return ref ? `${ref} уже изменили. Обновите и ответьте снова.` : "Данные уже изменили. Обновите страницу.";
  }
  return error.message;
}

/** Загрузка. */
export function Loading() {
  return <Spinner label="Загрузка…" aria-label="Загрузка" />;
}

/** Ошибка загрузки с повтором. */
export function Failure({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <Banner
      status="error"
      title={errorText(error)}
      endContent={onRetry ? <Button label="Повторить" size="sm" onClick={onRetry} /> : undefined}
    />
  );
}

/** Пусто: что здесь появится и откуда. */
export function Empty({ title, hint }: { title: string; hint?: string }) {
  return <EmptyState title={title} description={hint} isCompact headingLevel={3} />;
}

/** Показывает загрузку или ошибку, иначе — содержимое. */
export function Show<T>({ loaded, children }: { loaded: Loaded<T>; children: (data: T) => ReactNode }) {
  if (loaded.error) return <Failure error={loaded.error} onRetry={loaded.reload} />;
  if (loaded.data === undefined) return <Loading />;
  return <>{children(loaded.data)}</>;
}

export function formatTime(value: string | null | undefined): string {
  if (!value) return "";
  return new Date(value).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" });
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "";
  return new Date(value).toLocaleDateString("ru-RU");
}

export function formatClock(value: string | null | undefined): string {
  if (!value) return "";
  return new Date(value).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
}
