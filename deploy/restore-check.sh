#!/bin/sh
# Проверка восстановления: последняя копия (или указанная) разворачивается
# во временную базу, считаются строки основных таблиц, база удаляется.
#   restore-check.sh [файл.dump]
set -eu

file="${1:-$(ls -1t /backups/atlas-*.dump | head -1)}"
check="atlas_restore_check"
echo "restore: $file"
psql -v ON_ERROR_STOP=1 -d postgres -c "DROP DATABASE IF EXISTS $check" -c "CREATE DATABASE $check"
trap 'psql -d postgres -c "DROP DATABASE IF EXISTS $check" >/dev/null' EXIT
pg_restore --no-owner --exit-on-error --dbname="$check" "$file"
psql -v ON_ERROR_STOP=1 -d "$check" -At -c "
  SELECT 'projects ' || count(*) FROM projects
  UNION ALL SELECT 'tasks ' || count(*) FROM tasks
  UNION ALL SELECT 'decisions ' || count(*) FROM decisions
  UNION ALL SELECT 'sections ' || count(*) FROM sections
  UNION ALL SELECT 'events ' || count(*) FROM events
  UNION ALL SELECT 'last event ' || coalesce(max(at)::text, '-') FROM events"
echo "restore: ok"
