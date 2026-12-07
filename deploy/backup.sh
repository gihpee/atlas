#!/bin/sh
# Копия базы: pg_dump в /backups, старше BACKUP_KEEP_DAYS — удаляются,
# при заданном BACKUP_REMOTE копия уходит туда через rclone.
# backup.sh          — одна копия сейчас;
# backup.sh --daily  — копия каждый день в BACKUP_AT (UTC).
set -eu

dump() {
	name="atlas-$(date -u +%Y%m%d-%H%M%S).dump"
	pg_dump --format=custom --file="/backups/$name.part"
	mv "/backups/$name.part" "/backups/$name"
	echo "backup: /backups/$name $(du -h "/backups/$name" | cut -f1)"
	find /backups -name 'atlas-*.dump' -mtime +"${BACKUP_KEEP_DAYS:-14}" -delete
	if [ -n "${BACKUP_REMOTE:-}" ]; then
		rclone copyto "/backups/$name" "$BACKUP_REMOTE/$name"
		echo "backup: copied to $BACKUP_REMOTE/$name"
	fi
}

seconds_until() {
	now=$(date -u +%s)
	target=$(date -u -d "$(date -u +%Y-%m-%d) $1:00" +%s 2>/dev/null || date -u -D '%Y-%m-%d %H:%M:%S' -d "$(date -u +%Y-%m-%d) $1:00" +%s)
	[ "$target" -le "$now" ] && target=$((target + 86400))
	echo $((target - now))
}

if [ "${1:-}" = "--daily" ]; then
	while true; do
		wait=$(seconds_until "${BACKUP_AT:-03:30}")
		echo "backup: next in ${wait}s"
		sleep "$wait"
		dump || echo "backup: FAILED" >&2
	done
else
	dump
fi
