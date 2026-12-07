import { api } from "../api/client";
import { Show, Status } from "../components/common";
import { Markdown } from "../components/Markdown";
import { useLoad } from "../load";

const KIND: Record<string, string> = {
  deferred: "отложено",
  rejected: "отвергнуто",
  debt: "временный обход",
  waiting: "ждёт условия",
};

export function DeferredPage({ project }: { project: string }) {
  const items = useLoad(() => api.deferred(project), [project]);
  return (
    <Show loaded={items}>
      {(list) =>
        list.length ? (
          <div className="deferred">
            {list.map((item) => (
              <article key={item.ref} className={`deferred-item status-${item.status}`}>
                <h3>
                  <span className="ref">{item.ref}</span> {item.title} <Status value={item.status} />{" "}
                  <span className="muted">{KIND[item.kind]}</span>
                </h3>
                {item.now && <p>Сейчас: {item.now}</p>}
                {item.concern && <Markdown text={item.concern} />}
                {item.why_not_now && <p>Почему не сейчас: {item.why_not_now}</p>}
                <p>Когда вернуться: {item.return_when}</p>
                {item.resolution && <p className="muted">Итог: {item.resolution}</p>}
              </article>
            ))}
          </div>
        ) : (
          <p className="muted">Отложенного нет.</p>
        )
      }
    </Show>
  );
}
