#!/usr/bin/env bash
# One-time server setup for Warrant. Run as root. NOT run by anyone yet: the owner approves it first.
# Creates the user, directories and env files. It does not start or enable any service and does not touch Caddy.
#   bootstrap.sh <git-url>
set -euo pipefail

REPO=${1:?git url needed}
BRANCH=${WARRANT_BRANCH:-rebuild}
APP=/opt/warrant
[ "$(id -u)" = 0 ] || { echo "Run as root." >&2; exit 1; }

id warrant >/dev/null 2>&1 || useradd --system --home-dir /var/lib/warrant --shell /usr/sbin/nologin warrant
install -d -o warrant -g warrant -m 0750 /var/lib/warrant
install -d -o warrant -g warrant -m 0700 /var/backups/warrant
install -d -o root -g warrant -m 0750 /etc/warrant
install -d -o warrant -g warrant -m 0755 "$APP"
install -d -o warrant -g warrant -m 0700 /var/lib/warrant/volunteer/no-model

if [ ! -d "$APP/.git" ]; then
  runuser -u warrant -- env HOME=/var/lib/warrant git clone --branch "$BRANCH" "$REPO" "$APP"
fi
for n in demo volunteer; do
  f=/etc/warrant/warrant-$n.env
  [ -e "$f" ] || install -m 0640 -o root -g warrant "$APP/deploy/env/warrant-$n.env.example" "$f"
done

cat <<MSG
Done. Not started. Next, by hand:
  1. Edit /etc/warrant/warrant-*.env (set a step-up code).
  2. Copy models/ and the training keys to the server (see deploy/README.md), then run: $APP/deploy/deploy.sh
  3. Review the units, then: systemctl enable --now warrant-demo   (and warrant-volunteer, when approved)
MSG
