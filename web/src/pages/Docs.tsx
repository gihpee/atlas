import { useState } from "react";
import { api, type Schemas } from "../api/client";
import { formatDate, formatTime, Show } from "../components/common";
import { Markdown } from "../components/Markdown";
import { useLoad } from "../load";
import { href } from "../router";

const KINDS: [string, string][] = [
  ["rule", "Правила"],
  ["concept", "Концепция"],
  ["reference", "Справка"],
  ["lesson", "Уроки"],
];

export function DocsPage({ project }: { project: string }) {
  const docs = useLoad(() => api.docs(project), [project]);
  return (
    <Show loaded={docs}>
      {(items) => (
        <div className="docs">
          {KINDS.map(([kind, title]) => {
            const list = items.filter((d) => d.kind === kind);
            return list.length ? (
              <section key={kind}>
                <h2>{title}</h2>
                <ul>
                  {list.map((d) => (
                    <li key={d.ref}>
                      <a href={href({ page: "doc", project, slug: d.ref })}>{d.title}</a>{" "}
                      <span className="muted">
                        {d.ref} · разделов {d.sections} · {formatDate(d.updated_at)}
                        {d.areas.length > 0 && <> · {d.areas.join(", ")}</>}
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            ) : null;
          })}
          {!items.length && <p className="muted">Документов нет.</p>}
        </div>
      )}
    </Show>
  );
}

function History({ project, slug, section }: { project: string; slug: string; section: string }) {
  const versions = useLoad(() => api.history(project, slug, section), [project, slug, section]);
  return (
    <Show loaded={versions}>
      {(items) => (
        <ol className="history" reversed>
          {[...items].reverse().map((v) => (
            <li key={v.version}>
              <p className="muted">
                v{v.version} · {formatTime(v.at)} · {v.human}
                {v.basis && <> · основание {v.basis}</>}
              </p>
              <Markdown text={v.body} />
            </li>
          ))}
        </ol>
      )}
    </Show>
  );
}

function Section({ project, slug, section }: { project: string; slug: string; section: Schemas["SectionView"] }) {
  const [open, setOpen] = useState(false);
  const id = section.ref.split("#")[1];
  return (
    <section className="doc-section" id={id}>
      <h2>{section.heading}</h2>
      <p className="muted">
        {section.ref} · v{section.version} · {formatDate(section.updated_at)}
        {section.basis && <> · основание {section.basis}</>}{" "}
        <button className="link" onClick={() => setOpen(!open)}>
          {open ? "скрыть историю" : "история"}
        </button>
      </p>
      {open ? <History project={project} slug={slug} section={id} /> : <Markdown text={section.body} />}
    </section>
  );
}

export function DocPage({ project, slug }: { project: string; slug: string }) {
  const doc = useLoad(() => api.doc(project, slug), [project, slug]);
  return (
    <Show loaded={doc}>
      {(data) => (
        <article className="doc">
          <h1>{data.title}</h1>
          <p className="muted">
            {data.ref} · {data.kind} · версия {data.version}
            {data.areas.length > 0 && <> · {data.areas.join(", ")}</>}
          </p>
          {data.sections.map((section) => (
            <Section key={section.ref} project={project} slug={slug} section={section} />
          ))}
        </article>
      )}
    </Show>
  );
}
