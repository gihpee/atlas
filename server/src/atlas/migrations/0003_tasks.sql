CREATE TABLE tasks (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id          bigint NOT NULL REFERENCES projects (id),
    number              integer NOT NULL,
    title               text NOT NULL,
    status              text NOT NULL DEFAULT 'draft' CHECK (status IN (
                            'draft', 'ready', 'in_progress', 'submitted', 'deployed', 'accepted', 'cancelled')),
    round               integer NOT NULL DEFAULT 1,
    -- Бриф: поля шаблона заданий (DESIGN.md, раздел 4.4).
    goal                text NOT NULL,
    terms               text,
    current_state       text,
    current_state_as_of date,
    drafts              text,
    work                text NOT NULL,
    out_of_scope        text,
    checks              text NOT NULL,
    acceptance          text,
    areas               text[] NOT NULL DEFAULT '{}',
    -- Путь исходного документа при переносе.
    source              text,
    version             integer NOT NULL DEFAULT 1,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, number)
);

CREATE TABLE task_steps (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    task_id    bigint NOT NULL REFERENCES tasks (id),
    -- Номер шага не меняется и не используется повторно: на него ссылается исполнитель.
    number     integer NOT NULL,
    position   integer NOT NULL,
    title      text NOT NULL,
    status     text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'in_progress', 'done', 'skipped')),
    session_id bigint REFERENCES sessions (id),
    note       text,
    removed_at timestamptz,
    version    integer NOT NULL DEFAULT 1,
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (task_id, number)
);

CREATE TABLE reports (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    task_id    bigint NOT NULL REFERENCES tasks (id),
    round      integer NOT NULL,
    human_id   bigint NOT NULL REFERENCES humans (id),
    session_id bigint REFERENCES sessions (id),
    done       text NOT NULL,
    not_done   text,
    checks     text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE reviews (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    task_id    bigint NOT NULL REFERENCES tasks (id),
    round      integer NOT NULL,
    kind       text NOT NULL CHECK (kind IN ('code', 'acceptance')),
    verdict    text NOT NULL CHECK (verdict IN ('accept', 'changes')),
    summary    text NOT NULL,
    fix_plan   text,
    human_id   bigint NOT NULL REFERENCES humans (id),
    session_id bigint REFERENCES sessions (id),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE findings (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint NOT NULL REFERENCES projects (id),
    number     integer NOT NULL,
    task_id    bigint NOT NULL REFERENCES tasks (id),
    round      integer NOT NULL,
    report_id  bigint REFERENCES reports (id),
    review_id  bigint REFERENCES reviews (id),
    kind       text NOT NULL CHECK (kind IN ('error', 'discrepancy', 'question', 'idea', 'lesson')),
    severity   text CHECK (severity IN ('critical', 'major', 'minor')),
    text       text NOT NULL,
    status     text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'fixed', 'converted', 'dismissed')),
    -- Причина отклонения или идентификатор сущности, в которую превращена находка.
    resolution text,
    version    integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, number),
    CHECK ((report_id IS NULL) <> (review_id IS NULL)),
    CHECK ((kind IN ('error', 'discrepancy')) = (severity IS NOT NULL))
);

CREATE INDEX findings_task ON findings (task_id, status);
