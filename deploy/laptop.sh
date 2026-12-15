#!/usr/bin/env bash
# Run the demo on a laptop with no internet. Demo mode only: trained model, nothing recorded.
#   laptop.sh prepare   once, WITH internet: install, build the web app, check the model
#   laptop.sh check     before the show, no internet needed: is everything in place?
#   laptop.sh run       start the API and the built web app on http://127.0.0.1:8180 (Ctrl-C stops it)
#   laptop.sh run --fresh   same, with an empty decision history (copies the signing keys, nothing else)
# Volunteer collection is never started from here.
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
PORT=${WARRANT_PORT:-8180}
cd "$ROOT"

need() { [ -e "$1" ] || { echo "MISSING: $1  ($2)" >&2; missing=1; }; }

check() {
  missing=0
  need .venv/bin/uvicorn "run: deploy/laptop.sh prepare (online)"
  need web/dist/index.html "run: deploy/laptop.sh prepare (online)"
  need models/meta.json "run: make train (needs data/sessions.jsonl) or copy models/ from the build machine"
  need eval/results.json "run: make eval, or copy eval/ from the build machine; /results shows nothing without it"
  need var/keys "the customer signing keys the model was trained with"
  if [ -d "${HOME}/.cache/ms-playwright" ]; then echo "playwright browsers: present (needed only for live agent runs)"
  else echo "note: no playwright browsers; live agent runs (traffic.demo) will not work. See docs/DEMO.md fallbacks."; fi
  [ "$missing" = 0 ] && echo "Ready. Start with: deploy/laptop.sh run"
  return "$missing"
}

case "${1:-}" in
  prepare)
    command -v uv >/dev/null || { echo "uv is not installed" >&2; exit 1; }
    uv sync --group dev --group traffic
    (cd web && npm ci --no-audit --no-fund && npm run build)
    if [ -d "${HOME}/.cache/ms-playwright" ]; then :; else uv run playwright install chromium; fi
    check || echo "Prepare finished, but the items above still need the build machine's files." >&2
    ;;
  check) check ;;
  run)
    check
    var=${WARRANT_VAR_DIR:-$ROOT/var}
    if [ "${2:-}" = "--fresh" ]; then
      var=$(mktemp -d "$ROOT/var/run-XXXXXX")
      cp -a "$ROOT/var/keys" "$var/keys"
      echo "fresh state in $var (delete it after the show)"
    fi
    # The API serves the built web app from web/dist, so one process is the whole demo.
    export WARRANT_VAR_DIR="$var" WARRANT_COLLECT=0 UV_OFFLINE=1 HF_HUB_OFFLINE=1
    unset BANK_URL
    echo "Demo: http://127.0.0.1:$PORT   Live board: /console   Bank page: /bank"
    exec .venv/bin/uvicorn warrant.api.main:app --host 127.0.0.1 --port "$PORT" --workers 1 --no-server-header
    ;;
  *) sed -n '2,8p' "$0"; exit 2 ;;
esac
