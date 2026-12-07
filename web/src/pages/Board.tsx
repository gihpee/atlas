import { api, type TaskCard } from "../api/client";
import { Show } from "../components/common";
import { useLoad } from "../load";
import { href } from "../router";

const COLUMNS = [
  ["ready", "Готова"],
  ["in_progress", "В работе"],
  ["submitted", "Сдана"],
  ["deployed", "Выкачена"],
  ["accepted", "Принята"],
] as const;

function Card({ project, card }: { project: string; card: TaskCard }) {
  const number = Number(card.ref.split("-").pop());
  return (
    <a className={`card${card.blocked.length ? " blocked" : ""}`} href={href({ page: "task", project, number })}>
      <div className="card-head">
        <span className="ref">{card.ref}</span>
        {card.round > 1 && <span className="muted">круг {card.round}</span>}
      </div>
      <div className="card-title">{card.title}</div>
      {card.areas.length > 0 && <div className="areas">{card.areas.join(", ")}</div>}
      {card.blocked.map((reason) => (
        <div key={reason} className="blocked-reason">
          {reason}
        </div>
      ))}
    </a>
  );
}

export function BoardPage({ project }: { project: string }) {
  const board = useLoad(() => api.board(project), [project]);
  return (
    <Show loaded={board}>
      {(data) => (
        <>
          <div className="board">
            {COLUMNS.map(([status, title]) => (
              <section key={status} className="column" aria-label={title}>
                <h2>
                  {title} <span className="muted">{data.columns[status]?.length ?? 0}</span>
                </h2>
                {(data.columns[status] ?? []).map((card) => (
                  <Card key={card.ref} project={project} card={card} />
                ))}
              </section>
            ))}
          </div>
          {[
            ["Черновики", data.drafts],
            ["Отменённые", data.cancelled],
          ].map(([title, cards]) =>
            (cards as TaskCard[]).length ? (
              <section key={title as string} className="aside-list">
                <h2>{title as string}</h2>
                <div className="cards-row">
                  {(cards as TaskCard[]).map((card) => (
                    <Card key={card.ref} project={project} card={card} />
                  ))}
                </div>
              </section>
            ) : null,
          )}
        </>
      )}
    </Show>
  );
}
