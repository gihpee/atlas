-- Открытый сервис (DESIGN.md, раздел 14).

-- Пароль входа в веб: хеш scrypt с солью. Человек без пароля в веб не входит.
ALTER TABLE humans ADD COLUMN password_hash text;
CREATE UNIQUE INDEX humans_name_lower ON humans (lower(name));

-- Ключи доступа: имя (обычно машина) и последнее использование.
ALTER TABLE access_keys ADD COLUMN name text NOT NULL DEFAULT '';
ALTER TABLE access_keys ADD COLUMN last_used_at timestamptz;
CREATE INDEX access_keys_human ON access_keys (human_id, created_at);

CREATE TABLE project_members (
    project_id bigint NOT NULL REFERENCES projects (id),
    human_id   bigint NOT NULL REFERENCES humans (id),
    role       text NOT NULL CHECK (role IN ('owner', 'member')),
    added_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (project_id, human_id)
);
CREATE INDEX project_members_human ON project_members (human_id);

-- Нынешний доступ сохраняется: до этой миграции каждый человек действовал как владелец каждого проекта.
INSERT INTO project_members (project_id, human_id, role)
SELECT p.id, h.id, 'owner' FROM projects p CROSS JOIN humans h WHERE NOT h.system;

-- Ключ проекта уникален среди проектов одного человека (проверяет core/projects.py), а не во всём сервисе.
ALTER TABLE projects DROP CONSTRAINT projects_key_key;
CREATE INDEX projects_key ON projects (key);
ALTER TABLE projects ADD COLUMN created_by bigint REFERENCES humans (id);

-- Приглашение в проект: одноразовая ссылка, в базе хеш токена.
CREATE TABLE invites (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint NOT NULL REFERENCES projects (id),
    token_hash text NOT NULL UNIQUE,
    role       text NOT NULL CHECK (role IN ('owner', 'member')),
    created_by bigint NOT NULL REFERENCES humans (id),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    used_by    bigint REFERENCES humans (id),
    used_at    timestamptz,
    revoked_at timestamptz
);
CREATE INDEX invites_project ON invites (project_id, created_at);
