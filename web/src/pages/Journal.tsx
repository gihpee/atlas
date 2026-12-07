import { api } from "../api/client";
import { formatTime, Ref, Show } from "../components/common";
import { author, eventText } from "../events";
import { useLoad } from "../load";
import { href } from "../router";

function Month({ project, month }: { project: string; month: string }) {
  const events = useLoad(() => api.journal(project, month), [project, month]);
  return (
    <Show loaded={events}>
      {(items) => (
        <table className="journal">
          <tbody>
            {[...items].reverse().map((event) => (
              <tr key={event.id}>
                <td className="muted">{formatTime(event.at)}</td>
                <td>
                  <Ref project={project} value={event.entity} />
                </td>
                <td>{eventText(event)}</td>
                <td className="muted">{author(event)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Show>
  );
}

export function JournalPage({ project, month }: { project: string; month?: string }) {
  const months = useLoad(() => api.months(project), [project]);
  return (
    <Show loaded={months}>
      {(items) => {
        const current = month ?? items[0]?.month;
        return (
          <>
            <nav className="months">
              {items.map((m) => (
                <a key={m.month} href={href({ page: "journal", project, month: m.month })} aria-current={m.month === current}>
                  {m.month} <span className="muted">{m.events}</span>
                </a>
              ))}
            </nav>
            {current ? <Month project={project} month={current} /> : <p className="muted">Событий нет.</p>}
          </>
        );
      }}
    </Show>
  );
}
