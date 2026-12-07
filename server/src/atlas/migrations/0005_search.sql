-- Полнотекстовый поиск с русской конфигурацией (DESIGN.md, раздел 8: search).
-- Заголовок весит больше текста.

ALTER TABLE tasks ADD COLUMN search tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('russian', title), 'A')
    || setweight(to_tsvector('russian',
        goal || ' ' || work || ' ' || checks || ' ' || coalesce(terms, '') || ' ' || coalesce(current_state, '')
        || ' ' || coalesce(drafts, '') || ' ' || coalesce(out_of_scope, '') || ' ' || coalesce(acceptance, '')), 'B')
) STORED;
CREATE INDEX tasks_search ON tasks USING gin (search);

ALTER TABLE documents ADD COLUMN search tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('russian', title), 'A')
) STORED;
CREATE INDEX documents_search ON documents USING gin (search);

ALTER TABLE sections ADD COLUMN search tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('russian', heading), 'A') || setweight(to_tsvector('russian', body), 'B')
) STORED;
CREATE INDEX sections_search ON sections USING gin (search);

ALTER TABLE decisions ADD COLUMN search tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('russian', title), 'A')
    || setweight(to_tsvector('russian',
        question || ' ' || coalesce(choice, '') || ' ' || coalesce(default_choice, '')), 'B')
    || setweight(jsonb_to_tsvector('russian', options, '["string"]'), 'C')
) STORED;
CREATE INDEX decisions_search ON decisions USING gin (search);

ALTER TABLE deferred ADD COLUMN search tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('russian', title), 'A')
    || setweight(to_tsvector('russian',
        coalesce(now, '') || ' ' || coalesce(concern, '') || ' ' || coalesce(why_not_now, '') || ' ' || return_when
        || ' ' || coalesce(resolution, '')), 'B')
) STORED;
CREATE INDEX deferred_search ON deferred USING gin (search);

ALTER TABLE findings ADD COLUMN search tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('russian', text), 'B') || setweight(to_tsvector('russian', coalesce(resolution, '')), 'C')
) STORED;
CREATE INDEX findings_search ON findings USING gin (search);
