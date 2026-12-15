#!/usr/bin/env bash
# Update Warrant: pull, uv sync, build the web app, restart, check health. Roll back on any failure.
# Run as root on the server. Touches only the Warrant units. Never touches Caddy.
#   deploy.sh
# Overrides (mostly for tests): WARRANT_APP, WARRANT_BRANCH, WARRANT_UNITS (space separated, empty = no systemd),
# WARRANT_RUN_AS (empty = run as the current user), WARRANT_WEB_BUILD (command, gets the output dir as $1).
set -euo pipefail

APP=${WARRANT_APP:-/opt/warrant}
BRANCH=${WARRANT_BRANCH:-rebuild}
UNITS=${WARRANT_UNITS-warrant-demo warrant-volunteer}
RUN_AS=${WARRANT_RUN_AS-warrant}
HEALTH_TRIES=${WARRANT_HEALTH_TRIES:-30}
HOME_DIR=${WARRANT_HOME:-/var/lib/warrant}

declare -A PORT=([warrant-demo]=8180 [warrant-volunteer]=8181)

if [ -n "$RUN_AS" ]; then
  [ "$(id -u)" = 0 ] || { echo "Run as root." >&2; exit 1; }
  as_app() { runuser -u "$RUN_AS" -- env HOME="$HOME_DIR" "$@"; }
else
  as_app() { env "$@"; }
fi

default_build() { (cd "$APP/web" && npm ci --no-audit --no-fund && npm run build -- --outDir "$1" --emptyOutDir); }
build_web() { # $1 = output dir
  if [ -n "${WARRANT_WEB_BUILD:-}" ]; then as_app bash -c "$WARRANT_WEB_BUILD" _ "$1"; else as_app bash -c "$(declare -f default_build); APP=$APP; default_build $1"; fi
}

healthy() { # $1 = unit
  local u=$1 port body
  port=${PORT[$u]:-}
  [ -n "$port" ] || return 0
  for _ in $(seq 1 "$HEALTH_TRIES"); do
    if body=$(curl -fsS --max-time 3 "http://127.0.0.1:$port/api/health" 2>/dev/null); then
      # Demo mode must have its model. Volunteer mode has none by design.
      if [ "$u" = warrant-demo ] && ! grep -Eq '"model_loaded": ?true' <<<"$body"; then :; else
        echo "$u healthy: $body"; return 0
      fi
    fi
    sleep 2
  done
  echo "$u failed its health check." >&2
  return 1
}

restart_all() {
  [ -n "$UNITS" ] || return 0
  systemctl daemon-reload
  local u
  for u in $UNITS; do
    # Only restart what is already running or enabled. A first start is the owner's decision.
    if systemctl is-active --quiet "$u" || systemctl is-enabled --quiet "$u" 2>/dev/null; then
      systemctl restart "$u"
    else
      echo "$u is neither active nor enabled: not started."
    fi
  done
  for u in $UNITS; do
    if systemctl is-active --quiet "$u"; then healthy "$u" || return 1; fi
  done
}

install_units() {
  [ -n "$UNITS" ] || return 0
  local f
  for f in "$APP"/deploy/systemd/warrant-*.service "$APP"/deploy/systemd/warrant-*.timer; do
    install -m 644 "$f" /etc/systemd/system/
  done
  chmod +x "$APP"/deploy/*.sh
}

prev=$(as_app git -C "$APP" rev-parse HEAD)
echo "current: $prev"

rollback() {
  trap - ERR
  echo "Deploy failed. Rolling back to $prev." >&2
  as_app git -C "$APP" reset --hard "$prev"
  as_app bash -c "cd '$APP' && uv sync --frozen --no-dev" || echo "uv sync failed during rollback." >&2
  if [ -d "$APP/web/dist.prev" ]; then
    rm -rf "$APP/web/dist.failed"
    [ -d "$APP/web/dist" ] && mv "$APP/web/dist" "$APP/web/dist.failed"
    mv "$APP/web/dist.prev" "$APP/web/dist"
  fi
  install_units || true
  restart_all || echo "Rollback restart did not become healthy. Look at: journalctl -u warrant-demo -u warrant-volunteer -n 80" >&2
  exit 1
}
trap rollback ERR
set -E

as_app git -C "$APP" fetch --quiet origin "$BRANCH"
as_app git -C "$APP" merge --ff-only "origin/$BRANCH"
echo "new: $(as_app git -C "$APP" rev-parse HEAD)"

as_app bash -c "cd '$APP' && uv sync --frozen --no-dev"

# Build beside the live dist, so a failed build never leaves a half-written site.
as_app rm -rf "$APP/web/dist.new" "$APP/web/dist.prev"
build_web "$APP/web/dist.new"
[ -f "$APP/web/dist.new/index.html" ] || { echo "web build produced no index.html" >&2; false; }
[ -d "$APP/web/dist" ] && as_app mv "$APP/web/dist" "$APP/web/dist.prev"
as_app mv "$APP/web/dist.new" "$APP/web/dist"

install_units
restart_all

trap - ERR
as_app rm -rf "$APP/web/dist.prev" "$APP/web/dist.failed"
echo "deployed $(as_app git -C "$APP" rev-parse --short HEAD)"
[ -f "$APP/models/meta.json" ] || echo "warning: $APP/models/meta.json is missing; the demo instance has no model." >&2
