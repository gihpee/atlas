CREATE TABLE humans (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Ключ доступа хранится хешем SHA-256: ключ случайный и длинный, соль не нужна.
CREATE TABLE access_keys (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    human_id   bigint NOT NULL REFERENCES humans (id),
    key_hash   text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz
);
