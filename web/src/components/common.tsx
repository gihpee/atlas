import type { ReactNode } from "react";
import { ApiError } from "../api/client";
import type { Loaded } from "../load";
import { refHref } from "../router";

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

export function Status({ value }: { value: string }) {
  return <span className={`status status-${value}`}>{STATUS_TEXT[value] ?? value}</span>;
}

export function Ref({ project, value }: { project: string; value: string }) {
  const link = refHref(project, value);
  return link ? (
    <a className="ref" href={link}>
      {value}
    </a>
  ) : (
    <span className="ref">{value}</span>
  );
}

/** Показывает загрузку или ошибку, иначе — содержимое. */
export function Show<T>({ loaded, children }: { loaded: Loaded<T>; children: (data: T) => ReactNode }) {
  if (loaded.error) {
    const text = loaded.error instanceof ApiError ? loaded.error.message : "Сервис недоступен.";
    return <p className="error">{text}</p>;
  }
  if (loaded.data === undefined) return <p className="muted">Загрузка…</p>;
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
