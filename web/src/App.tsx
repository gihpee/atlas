import { useEffect, useState } from "react";

type Health = "checking" | "ok" | "unavailable";

export function App() {
  const [health, setHealth] = useState<Health>("checking");

  useEffect(() => {
    fetch("/api/health")
      .then((response) => setHealth(response.ok ? "ok" : "unavailable"))
      .catch(() => setHealth("unavailable"));
  }, []);

  return (
    <main>
      <h1>Atlas</h1>
      <p>Сервис: {HEALTH_TEXT[health]}</p>
    </main>
  );
}

const HEALTH_TEXT: Record<Health, string> = {
  checking: "проверка…",
  ok: "работает",
  unavailable: "недоступен",
};
