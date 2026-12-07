import { api, type Schemas } from "../api/client";
import { formatDate, formatTime, Ref, Show, Status } from "../components/common";
import { Markdown } from "../components/Markdown";
import { author, eventText } from "../events";
import { useLoad } from "../load";

type Task = Schemas["TaskView"];

const BRIEF: [keyof Task, string][] = [
  ["goal", "Цель"],
  ["terms", "Термины"],
  ["current_state", "Что есть сейчас"],
  ["drafts", "Черновики"],
  ["work", "Что сделать"],
  ["out_of_scope", "Не входит"],
  ["checks", "Проверка до сдачи"],
  ["acceptance", "Приёмка"],
];

function Rounds({ task }: { task: Task }) {
  const rounds = [...new Set([...task.reports.map((r) => r.round), ...task.reviews.map((r) => r.round)])].sort();
  if (!rounds.length) return null;
  return (
    <section>
      <h2>Круги</h2>
      {rounds.map((round) => (
        <div key={round} className="round">
          <h3>Круг {round}</h3>
          {task.reports
            .filter((r) => r.round === round)
            .map((report) => (
              <div key={report.created_at} className="report">
                <h4>Отчёт · {formatTime(report.created_at)}</h4>
                <Markdown text={report.done} />
                {report.not_done && (
                  <>
                    <h5>Не сделано</h5>
                    <Markdown text={report.not_done} />
                  </>
                )}
                <h5>Проверки</h5>
                <Markdown text={report.checks} />
              </div>
            ))}
          {task.reviews
            .filter((r) => r.round === round)
            .map((review) => (
              <div key={review.created_at} className={`review verdict-${review.verdict}`}>
                <h4>
                  Ревью {review.kind === "code" ? "кода" : "приёмки"}: {review.verdict === "accept" ? "принять" : "доработать"}
                </h4>
                <Markdown text={review.summary} />
                {review.fix_plan && (
                  <>
                    <h5>План исправлений</h5>
                    <Markdown text={review.fix_plan} />
                  </>
                )}
              </div>
            ))}
        </div>
      ))}
    </section>
  );
}

export function TaskPage({ project, number }: { project: string; number: number }) {
  const page = useLoad(() => api.task(project, number), [project, number]);
  return (
    <Show loaded={page}>
      {({ task, commits, events }) => (
        <article className="task">
          <header>
            <h1>
              <span className="ref">{task.ref}</span> {task.title}
            </h1>
            <p>
              <Status value={task.status} /> круг {task.round} · версия {task.version}
              {task.areas.length > 0 && <> · {task.areas.join(", ")}</>}
            </p>
            {task.blocked.map((reason) => (
              <p key={reason} className="blocked-reason">
                {reason}
              </p>
            ))}
          </header>

          {task.read.length > 0 && (
            <section>
              <h2>Что прочитать</h2>
              <ul>
                {task.read.map((item) => (
                  <li key={item.ref}>
                    <Ref project={project} value={item.ref} />
                    {item.note && <> — {item.note}</>}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {task.decisions.length > 0 && (
            <section>
              <h2>Решения</h2>
              <ul>
                {task.decisions.map((d) => (
                  <li key={d.ref}>
                    <Ref project={project} value={d.ref} /> {d.title} <Status value={d.status} />
                  </li>
                ))}
              </ul>
            </section>
          )}
          {BRIEF.map(([field, title]) =>
            task[field] ? (
              <section key={field}>
                <h2>
                  {title}
                  {field === "current_state" && task.current_state_as_of && (
                    <span className="muted"> на {formatDate(task.current_state_as_of)}</span>
                  )}
                </h2>
                <Markdown text={String(task[field])} />
              </section>
            ) : null,
          )}
          {task.steps.length > 0 && (
            <section>
              <h2>Шаги</h2>
              <ol className="steps">
                {task.steps.map((step) => (
                  <li key={step.number} value={step.number}>
                    <Status value={step.status} /> {step.title}
                    {step.decisions.map((d) => (
                      <span key={d}>
                        {" "}
                        ждёт <Ref project={project} value={d} />
                      </span>
                    ))}
                    {step.note && <div className="muted">{step.note}</div>}
                  </li>
                ))}
              </ol>
            </section>
          )}
          {(task.depends_on.length > 0 || task.grants.length > 0) && (
            <section>
              {task.depends_on.length > 0 && (
                <p>
                  Зависит от:{" "}
                  {task.depends_on.map((ref) => (
                    <Ref key={ref} project={project} value={ref} />
                  ))}
                </p>
              )}
              {task.grants.length > 0 && <p>Право править: {task.grants.join(", ")}</p>}
            </section>
          )}
          <Rounds task={task} />
          {task.findings.length > 0 && (
            <section>
              <h2>Находки</h2>
              <ul className="findings">
                {task.findings.map((f) => (
                  <li key={f.ref}>
                    <span className="ref">{f.ref}</span> <Status value={f.status} /> {f.kind}
                    {f.severity && `/${f.severity}`}, круг {f.round}: {f.text}
                    {f.resolution && <span className="muted"> → {f.resolution}</span>}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {commits.length > 0 && (
            <section>
              <h2>Коммиты</h2>
              <ul className="commits">
                {commits.map((c) => (
                  <li key={c.sha}>
                    <a href={c.url ?? undefined} className="ref">
                      {c.repo}@{c.sha.slice(0, 10)}
                    </a>{" "}
                    {c.subject}
                    {c.envs.length > 0 && <span className="muted"> · выкачен: {c.envs.join(", ")}</span>}
                  </li>
                ))}
              </ul>
            </section>
          )}
          <section>
            <h2>Лента</h2>
            <ul className="events">
              {events.map((event) => (
                <li key={event.id}>
                  <span className="muted">{formatTime(event.at)}</span> {eventText(event)}{" "}
                  <span className="muted">— {author(event)}</span>
                </li>
              ))}
            </ul>
          </section>
        </article>
      )}
    </Show>
  );
}
