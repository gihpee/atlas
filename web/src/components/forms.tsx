import { useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { errorText } from "./common";

/** Действие формы: занятость и ошибка последнего запуска. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(undefined);
    try {
      await action();
    } catch (failure) {
      setError(failure);
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, run };
}

/** Ошибка действия баннером; ничего, если ошибки нет. */
export function ActionError({ error }: { error: unknown }) {
  return error === undefined ? null : <Banner status="error" title={errorText(error)} />;
}

/** Необратимое действие в два нажатия: первое спрашивает, второе делает. */
export function ConfirmButton({
  label,
  confirmLabel,
  onConfirm,
}: {
  label: string;
  confirmLabel: string;
  onConfirm: () => Promise<void>;
}) {
  const [isAsking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!isAsking) return <Button size="sm" variant="ghost" label={label} onClick={() => setAsking(true)} />;
  return (
    <Button
      size="sm"
      variant="destructive"
      label={confirmLabel}
      isLoading={busy}
      onBlur={() => !busy && setAsking(false)}
      onClick={async () => {
        setBusy(true);
        try {
          await onConfirm();
        } finally {
          setBusy(false);
          setAsking(false);
        }
      }}
    />
  );
}
