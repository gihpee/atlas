import { type FormEvent, useState } from "react";
import { api, ApiError } from "../api/client";

export function Login({ onDone }: { onDone: () => void }) {
  const [key, setKey] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      await api.login(key);
      onDone();
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "Сервис недоступен.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <h1>Atlas</h1>
      <form onSubmit={submit}>
        <label htmlFor="key">Ключ доступа</label>
        <input id="key" type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} />
        <button type="submit" disabled={busy || !key.trim()}>
          Войти
        </button>
        {error && <p className="error">{error}</p>}
      </form>
      <p className="muted">Ключ выдаёт команда atlas add-human.</p>
    </main>
  );
}
