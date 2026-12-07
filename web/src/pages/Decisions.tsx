import { useState } from "react";
import { api, ApiError, type Decision } from "../api/client";
import { formatDate, Ref, Show, Status } from "../components/common";
import { Markdown } from "../components/Markdown";
import { useLoad } from "../load";

const number = (ref: string) => Number(ref.split("-").pop());

function Proposed({ project, decision, onDone }: { project: string; decision: Decision; onDone: () => void }) {
  const [choice, setChoice] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function resolve(outcome: "accept" | "reject") {
    setBusy(true);
    setError(undefined);
    try {
      await api.resolve(project, number(decision.ref), {
        outcome,
        choice: choice.trim() || null,
        base_version: decision.version,
      });
      onDone();
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "Сервис недоступен.");
    } finally {
      setBusy(false);
    }
  }

  const fallback = decision.choice ?? decision.default_choice;
  return (
    <article className="decision" aria-label={decision.ref}>
      <h3>
        <span className="ref">{decision.ref}</span> {decision.title}
      </h3>
      <Markdown text={decision.question} />
      {decision.options.length > 0 && (
        <ul>
          {decision.options.map((option) => (
            <li key={option.text}>
              {option.text}
              {option.rejected_because && <span className="muted"> — отказ: {option.rejected_because}</span>}
            </li>
          ))}
        </ul>
      )}
      {decision.choice && <p>Предлагается: <b>{decision.choice}</b></p>}
      {decision.default_choice && <p>По умолчанию: {decision.default_choice}</p>}
      {decision.waiting_tasks.length > 0 && (
        <p>
          Ждут:{" "}
          {decision.waiting_tasks.map((ref) => (
            <Ref key={ref} project={project} value={ref} />
          ))}
        </p>
      )}
      <div className="actions">
        <input
          aria-label="Другой выбор"
          placeholder={fallback ? `Другой выбор вместо «${fallback}»` : "Выбор"}
          value={choice}
          onChange={(e) => setChoice(e.target.value)}
        />
        <button onClick={() => resolve("accept")} disabled={busy || (!fallback && !choice.trim())}>
          Принять
        </button>
        <button className="secondary" onClick={() => resolve("reject")} disabled={busy}>
          Отклонить
        </button>
      </div>
      {error && <p className="error">{error}</p>}
    </article>
  );
}

export function DecisionsPage({ project }: { project: string }) {
  const proposed = useLoad(() => api.decisions(project, ["proposed"]), [project]);
  const resolved = useLoad(() => api.decisions(project, ["accepted", "rejected", "superseded"]), [project]);
  const reload = () => {
    proposed.reload();
    resolved.reload();
  };
  return (
    <>
      <section>
        <h2>Ждут ответа</h2>
        <Show loaded={proposed}>
          {(items) =>
            items.length ? (
              items.map((d) => <Proposed key={d.ref} project={project} decision={d} onDone={reload} />)
            ) : (
              <p className="muted">Предложенных решений нет.</p>
            )
          }
        </Show>
      </section>
      <section>
        <h2>Зафиксированные</h2>
        <Show loaded={resolved}>
          {(items) => (
            <ul className="resolved">
              {[...items]
                .sort((a, b) => (b.resolved_at ?? "").localeCompare(a.resolved_at ?? ""))
                .map((d) => (
                  <li key={d.ref}>
                    <span className="ref">{d.ref}</span> <Status value={d.status} /> {d.title}
                    {d.choice && <>: <b>{d.choice}</b></>}
                    {d.quote && <q>{d.quote}</q>}
                    <span className="muted">
                      {" "}
                      — {d.resolved_by} {formatDate(d.resolved_at)}
                      {d.superseded_by && <>, заменено {d.superseded_by}</>}
                    </span>
                  </li>
                ))}
            </ul>
          )}
        </Show>
      </section>
    </>
  );
}
