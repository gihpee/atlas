-- Git и выкатка (DESIGN.md, раздел 9).

-- Служебные авторы событий, например GitHub для вебхуков.
ALTER TABLE humans ADD COLUMN system boolean NOT NULL DEFAULT false;

-- owner/name на GitHub: по нему вебхук находит репозиторий проекта.
ALTER TABLE project_repos ADD COLUMN full_name text;
CREATE INDEX project_repos_full_name ON project_repos (lower(full_name));

CREATE TABLE commits (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    repo_id      bigint NOT NULL REFERENCES project_repos (id),
    sha          text NOT NULL CHECK (sha ~ '^[0-9a-f]{40}$'),
    message      text NOT NULL,
    author       text,
    url          text,
    committed_at timestamptz,
    branch       text,
    received_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (repo_id, sha)
);

CREATE TABLE commit_tasks (
    commit_id  bigint NOT NULL REFERENCES commits (id),
    task_id    bigint NOT NULL REFERENCES tasks (id),
    -- trailer — по трейлеру Atlas-Task, manual — операцией link_commit.
    source     text NOT NULL CHECK (source IN ('trailer', 'manual')),
    human_id   bigint NOT NULL REFERENCES humans (id),
    session_id bigint REFERENCES sessions (id),
    at         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (commit_id, task_id)
);
CREATE INDEX commit_tasks_task ON commit_tasks (task_id);

CREATE TABLE deploys (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    repo_id    bigint NOT NULL REFERENCES project_repos (id),
    sha        text NOT NULL CHECK (sha ~ '^[0-9a-f]{40}$'),
    env        text NOT NULL CHECK (env ~ '^[a-z0-9][a-z0-9_-]*$'),
    human_id   bigint NOT NULL REFERENCES humans (id),
    session_id bigint REFERENCES sessions (id),
    at         timestamptz NOT NULL DEFAULT now()
);

-- Первая выкатка на окружение, в которую вошёл коммит.
CREATE TABLE commit_envs (
    commit_id bigint NOT NULL REFERENCES commits (id),
    env       text NOT NULL,
    deploy_id bigint NOT NULL REFERENCES deploys (id),
    PRIMARY KEY (commit_id, env)
);

-- Повторная доставка вебхука не обрабатывается дважды.
CREATE TABLE webhook_deliveries (
    id          text PRIMARY KEY,
    event       text NOT NULL,
    repository  text,
    received_at timestamptz NOT NULL DEFAULT now()
);
