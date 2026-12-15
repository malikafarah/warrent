#!/usr/bin/env bash
# Backup every Warrant instance: SQLite files (consistent), volunteers.jsonl, collected/, keys. Kept 14 days.
# Runs as the warrant user from warrant-backup.timer. Never prints file contents.
set -euo pipefail
umask 077

STATE=${WARRANT_STATE_DIR:-/var/lib/warrant}
DEST=${WARRANT_BACKUP_DIR:-/var/backups/warrant}
KEEP_DAYS=${WARRANT_BACKUP_KEEP_DAYS:-14}
PY=${WARRANT_PYTHON:-$(command -v python3)}
stamp=$(date +%Y%m%d-%H%M%S)
out="$DEST/$stamp"
mkdir -p "$out"

sqlite_backup() { # $1 source, $2 destination
  "$PY" - "$1" "$2" <<'PYEOF'
import sqlite3, sys
src = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True, timeout=10)
dst = sqlite3.connect(sys.argv[2])
with dst:
    src.backup(dst)
dst.close(); src.close()
PYEOF
}

n=0
for inst in "$STATE"/*/; do
  [ -d "$inst" ] || continue
  name=$(basename "$inst")
  mkdir -p "$out/$name"
  if [ -f "$inst/warrant.db" ]; then sqlite_backup "$inst/warrant.db" "$out/$name/warrant.db"; n=$((n + 1)); fi
  if [ -f "$inst/volunteers.jsonl" ]; then
    # Take the same lock the API takes when it rewrites the file, so the copy is never half-written.
    lock="$inst/volunteers.jsonl.lock"
    if [ -f "$lock" ]; then flock -s -w 30 "$lock" cp "$inst/volunteers.jsonl" "$out/$name/volunteers.jsonl"
    else cp "$inst/volunteers.jsonl" "$out/$name/volunteers.jsonl"; fi
    n=$((n + 1))
  fi
  [ -d "$inst/collected" ] && cp -a "$inst/collected" "$out/$name/collected"
  [ -d "$inst/keys" ] && cp -a "$inst/keys" "$out/$name/keys"
  [ -f "$inst/agents.json" ] && cp "$inst/agents.json" "$out/$name/agents.json"
done

chmod -R go-rwx "$out"
if [ "$n" -eq 0 ]; then echo "nothing to back up under $STATE" >&2; rmdir "$out" 2>/dev/null || true; exit 1; fi
find "$DEST" -mindepth 1 -maxdepth 1 -type d -name '20*' -mtime +$((KEEP_DAYS - 1)) -exec rm -rf {} +
echo "backup written to $out"
