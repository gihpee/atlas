import { useCallback, useEffect, useState } from "react";

export type Loaded<T> = { data?: T; error?: Error; loading: boolean; reload: () => void };

/** Загружает данные при смене `deps`; `reload` повторяет запрос. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]): Loaded<T> {
  const [state, setState] = useState<{ data?: T; error?: Error; loading: boolean }>({ loading: true });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    setState((previous) => ({ ...previous, loading: true }));
    load().then(
      (data) => active && setState({ data, loading: false }),
      (error: Error) => active && setState({ error, loading: false }),
    );
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, attempt]);
  const reload = useCallback(() => setAttempt((n) => n + 1), []);
  return { ...state, reload };
}

/** Событие окна: решение приняли или отклонили, счётчик в шапке пересчитывается. */
export const DECISIONS_CHANGED = "atlas:decisions-changed";
