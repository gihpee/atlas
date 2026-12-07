CREATE TABLE documents (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint NOT NULL REFERENCES projects (id),
    slug       text NOT NULL CHECK (slug ~ '^[a-z0-9][a-z0-9-]*(/[a-z0-9][a-z0-9-]*)*$'),
    kind       text NOT NULL CHECK (kind IN ('rule', 'concept', 'reference', 'lesson')),
    title      text NOT NULL,
    areas      text[] NOT NULL DEFAULT '{}',
    source     text,
    version    integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, slug)
);

CREATE TABLE sections (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id bigint NOT NULL REFERENCES documents (id),
    slug        text NOT NULL CHECK (slug ~ '^[a-z0-9][a-z0-9-]*$'),
    position    integer NOT NULL,
    heading     text NOT NULL,
    body        text NOT NULL DEFAULT '',
    -- Основание последней правки: решение или задача.
    basis       text,
    removed_at  timestamptz,
    version     integer NOT NULL DEFAULT 1,
    updated_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (document_id, slug)
);

CREATE TABLE section_versions (
    section_id bigint NOT NULL REFERENCES sections (id),
    version    integer NOT NULL,
    heading    text NOT NULL,
    body       text NOT NULL,
    basis      text,
    human_id   bigint NOT NULL REFERENCES humans (id),
    session_id bigint REFERENCES sessions (id),
    at         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (section_id, version)
);

CREATE TABLE decisions (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id          bigint NOT NULL REFERENCES projects (id),
    number              integer NOT NULL,
    title               text NOT NULL,
    status              text NOT NULL DEFAULT 'proposed'
                            CHECK (status IN ('proposed', 'accepted', 'rejected', 'superseded')),
    question            text NOT NULL,
    -- Варианты: [{"text": ..., "rejected_because": ...}].
    options             jsonb NOT NULL DEFAULT '[]',
    choice              text,
    default_choice      text,
    supersedes          bigint REFERENCES decisions (id),
    proposed_by_human   bigint NOT NULL REFERENCES humans (id),
    proposed_by_session bigint REFERENCES sessions (id),
    resolved_by_human   bigint REFERENCES humans (id),
    resolved_by_session bigint REFERENCES sessions (id),
    quote               text,
    resolved_at         timestamptz,
    source              text,
    version             integer NOT NULL DEFAULT 1,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, number),
    CHECK (status <> 'accepted' OR choice IS NOT NULL)
);

CREATE TABLE deferred (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id  bigint NOT NULL REFERENCES projects (id),
    number      integer NOT NULL,
    kind        text NOT NULL CHECK (kind IN ('deferred', 'rejected', 'debt', 'waiting')),
    title       text NOT NULL,
    now         text,
    concern     text,
    why_not_now text,
    return_when text NOT NULL CHECK (return_when <> ''),
    status      text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'returned', 'closed')),
    -- Во что вернулось (идентификатор) или почему закрыто.
    resolution  text,
    source      text,
    version     integer NOT NULL DEFAULT 1,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, number),
    CHECK (status = 'open' OR resolution IS NOT NULL)
);
