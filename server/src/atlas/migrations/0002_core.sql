CREATE TABLE projects (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    key            text NOT NULL UNIQUE CHECK (key ~ '^[A-Z][A-Z0-9]{1,9}$'),
    name           text NOT NULL,
    -- Бюджет пакета контекста в токенах (DESIGN.md, раздел 7).
    context_budget integer NOT NULL DEFAULT 30000 CHECK (context_budget > 0),
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE project_repos (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id     bigint NOT NULL REFERENCES projects (id),
    name           text NOT NULL,
    url            text NOT NULL,
    default_branch text NOT NULL DEFAULT 'main',
    UNIQUE (project_id, name)
);

CREATE TABLE project_areas (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint NOT NULL REFERENCES projects (id),
    name       text NOT NULL CHECK (name ~ '^[a-z0-9][a-z0-9_-]*$'),
    repo       text,
    paths      text[] NOT NULL DEFAULT '{}',
    UNIQUE (project_id, name)
);

-- Номера сущностей внутри проекта: LF-42, LF-D-7, LF-B-3, LF-F-118.
CREATE TABLE counters (
    project_id bigint NOT NULL REFERENCES projects (id),
    kind       text NOT NULL,
    value      integer NOT NULL,
    PRIMARY KEY (project_id, kind)
);

CREATE TABLE sessions (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id   bigint NOT NULL REFERENCES projects (id),
    human_id     bigint NOT NULL REFERENCES humans (id),
    role         text NOT NULL CHECK (role IN ('coordinator', 'executor', 'reviewer')),
    task_number  integer,
    key_hash     text NOT NULL UNIQUE,
    started_at   timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((role = 'coordinator') = (task_number IS NULL))
);

CREATE INDEX sessions_human ON sessions (project_id, human_id, role, last_seen_at);

-- Неизменяемый журнал: изменение и его событие пишутся в одной транзакции.
CREATE TABLE events (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint NOT NULL REFERENCES projects (id),
    at         timestamptz NOT NULL DEFAULT now(),
    human_id   bigint NOT NULL REFERENCES humans (id),
    session_id bigint REFERENCES sessions (id),
    entity     text NOT NULL,
    type       text NOT NULL,
    data       jsonb NOT NULL DEFAULT '{}'
);

CREATE INDEX events_project ON events (project_id, id);
CREATE INDEX events_entity ON events (project_id, entity, id);

-- Связи между сущностями по их идентификаторам:
-- задача → решения, задача → что прочитать, решение → разделы и т. д.
CREATE TABLE links (
    project_id bigint NOT NULL REFERENCES projects (id),
    source     text NOT NULL,
    kind       text NOT NULL,
    target     text NOT NULL,
    note       text,
    position   integer NOT NULL DEFAULT 0,
    PRIMARY KEY (project_id, source, kind, target)
);

CREATE INDEX links_target ON links (project_id, target, kind);
