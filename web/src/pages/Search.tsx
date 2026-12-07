import { api } from "../api/client";
import { Ref, Show, Status } from "../components/common";
import { useLoad } from "../load";

/** Выдержка с совпадениями, выделенными **так**, без HTML. */
function Snippet({ text }: { text: string }) {
  return (
    <p className="snippet">
      {text.split("**").map((part, index) => (index % 2 ? <mark key={index}>{part}</mark> : part))}
    </p>
  );
}

export function SearchPage({ project, query }: { project: string; query: string }) {
  const hits = useLoad(() => (query ? api.search(project, query) : Promise.resolve([])), [project, query]);
  return (
    <Show loaded={hits}>
      {(items) =>
        items.length ? (
          <ul className="hits">
            {items.map((hit) => (
              <li key={hit.ref}>
                <Ref project={project} value={hit.ref} /> {hit.title} <Status value={hit.status} />
                <Snippet text={hit.snippet} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">Ничего не найдено.</p>
        )
      }
    </Show>
  );
}
