# Warrant deployment kit

Prepared, not installed. Nothing here has been run on a server, nothing is enabled, Caddy and DNS are untouched, and nothing is public. The owner decides when to go live.

## What is here

| File | Purpose |
|---|---|
| `systemd/warrant-demo.service` | Demo mode API on 127.0.0.1:8180. Trained model, `WARRANT_COLLECT=0`. |
| `systemd/warrant-volunteer.service` | Volunteer mode API on 127.0.0.1:8181. `WARRANT_COLLECT=1`, no model. |
| `systemd/warrant-backup.*` | Nightly backup. |
| `env/*.env.example` | Settings for each instance. Real files live in `/etc/warrant/`. |
| `Caddyfile` | Site file for `/etc/caddy/sites/warrant.caddy`: HTTPS, body limits, security headers, unbuffered SSE. |
| `bootstrap.sh` | One-time setup: user, directories, clone, env files. Starts nothing. |
| `deploy.sh` | Pull, `uv sync`, web build, restart, health check, rollback on failure. |
| `backup.sh` | `warrant.db`, `volunteers.jsonl`, `collected/`, keys. 14 days kept. |
| `volunteer_report.py` | Read-only check of `volunteers.jsonl` for junk sessions. |
| `laptop.sh` | Offline demo on a laptop. |

Both instances run one uvicorn worker, because open sessions live in memory. They bind to loopback only and run as the `warrant` system user with its own state directory under `/var/lib/warrant/`. `systemd-analyze security --offline=true` rates `warrant-demo.service` 1.1 OK.

## Two modes, never mixed

| | Demo mode | Volunteer mode |
|---|---|---|
| Unit, port | `warrant-demo`, 8180 | `warrant-volunteer`, 8181 |
| Host | `warrant.example.org` | `volunteer.warrant.example.org` |
| `WARRANT_COLLECT` | `0`: nothing is recorded | `1`: consented sessions go to `volunteers.jsonl` |
| Model | trained, from `models/` | none (`WARRANT_MODEL_DIR` points at an empty directory, so the API records only) |
| State | `/var/lib/warrant/demo` | `/var/lib/warrant/volunteer` |
| Reachable | whole app | the pages and `/api/bank/*` only; `/api/mandates`, `/api/decisions`, `/api/stats`, `/api/stream`, `/score` return 404 at Caddy |

Why separate: demo agent runs, judge clicks and rehearsals must never land in training data, and volunteers must not be scored by the model their data will later train. Do not run `traffic.demo` against the volunteer host.

## What needs the owner

1. Approve going live at all.
2. Host names and DNS records (two A/AAAA records), and ports 80 and 443 open on the server. Caddy gets the certificates by HTTP-01.
3. Edit the two host names in `Caddyfile` and copy it to `/etc/caddy/sites/warrant.caddy`. Check the main Caddyfile imports `sites/*.caddy`, then `caddy validate` and reload Caddy. The kit never does this.
4. Set a step-up code in each env file. `000000` is the repository default.
5. Put the trained `models/` directory on the server at `/opt/warrant/models` (it is not in git), with the customer keys the model was trained with in `/var/lib/warrant/demo/keys`. Copy them yourself; the scripts never read key files.
6. Make the basic-auth password hash for the volunteer host (`caddy hash-password`) and give the password only to invited volunteers.
7. Decide where off-machine backups go. `backup.sh` keeps copies on the same disk only.
8. Approve the API change below before the volunteer host is opened to people you do not know.

## First setup (owner runs, after approval)

```
sudo deploy/bootstrap.sh <git-url>          # user, dirs, clone, env files; starts nothing
sudoedit /etc/warrant/warrant-demo.env      # and warrant-volunteer.env
sudo /opt/warrant/deploy/deploy.sh          # installs the units, builds the web app
sudo systemctl enable --now warrant-demo    # demo first
sudo systemctl enable --now warrant-backup.timer
# volunteer mode only when approved:
sudo systemctl enable --now warrant-volunteer
```

`deploy.sh` restarts only units that are already active or enabled, so it never starts a service for the first time.

## Updating and rolling back

`sudo /opt/warrant/deploy/deploy.sh` records the current commit, fast-forwards `rebuild`, runs `uv sync --frozen --no-dev`, builds the web app into `web/dist.new` and swaps it in only if the build worked, restarts the units, and waits for `/api/health`. The demo must report `model_loaded: true`. If any step fails it resets to the previous commit, restores the previous `web/dist`, re-syncs, restarts, and exits 1. It does not touch Caddy.

Tested here with a temporary clone: a successful update and a forced build failure (rolled back to the old commit and old `dist`). Not tested here: real `uv sync`, the real npm build, `systemctl`, the health loop.

## Backups

`warrant-backup.timer` runs `backup.sh` at about 02:17 every night. SQLite files are copied with SQLite's online backup, `volunteers.jsonl` under the same lock file the API uses, and `keys/` is included because the demo cannot score without them. Backups are mode 0700 and contain private signing keys and volunteer data, so protect any off-machine copy.

Restore: stop the unit, copy the files back into `/var/lib/warrant/<instance>/`, start the unit.

## Junk sessions on a public volunteer instance

Recorded volunteer sessions go into our results, so a flood of fake ones damages the data. Today the API accepts any `POST /api/bank/session` with `volunteer.consent: true` from anyone who can reach it, and the consent flag is only what the client says. Measured on a local dry run: one unauthenticated request recorded one line in `volunteers.jsonl`.

What the kit does now, with no API change:
- The volunteer host is separate from the demo host and exposes only the pages and the four bank routes, with body limits (2 MB on `/api/bank/*`, 64 KB elsewhere).
- Basic auth with one shared password, given only to invited volunteers. This keeps out strangers, not a volunteer who shares the password.
- `volunteer_report.py` lists short sessions, sessions with no payment, and sessions with identical event timing. Run it before any data goes into `make data`.
- `python -m warrant.api.volunteers delete <pid>` removes a person's sessions.
- Do not run `make data` or `make train` on volunteer data straight from the server. Review first.

What the API should do before the host is opened wider (a change for the API owner, not made here):
1. **Invite codes.** New setting `WARRANT_INVITES_FILE`: one line per code, stored as a SHA-256 hash with an optional max-sessions number (default 5). Add `invite: str` to the `Volunteer` model. In `bank.start`, when `settings.collect` is true and `volunteer.consent` is true, look up the hash of `invite`. Unknown, revoked or used-up code returns 403 and creates no session. Bind a code to the first `pid` that uses it, so one code is one person. Never write the code to `volunteers.jsonl`.
2. **Sidecar index.** Append `{session_id, pid, code_hash_prefix, ip_hash, ts}` to `var/volunteer_index.jsonl` when a session is saved. Add `python -m warrant.api.volunteers revoke <code>`, which removes every session saved under that code, the same way `delete` does by `pid`. This lets us drop a leaked code and everything it produced.
3. **Rate and size caps.** In `SessionStore`, cap open sessions (today only the 1800 s TTL bounds them) and return 429 when full. Limit session starts per client IP per hour, reading the address from `X-Forwarded-For` only when the peer is 127.0.0.1 (Caddy). Keep `max_events`.
4. **Plausibility gate in `Collector.save`.** Skip writing a volunteer record unless the session has a payment and at least a set minimum of events (a setting, default 15, same idea as `volunteer_report.py`). Log the skip without the session body.
5. **Web.** The `/volunteer` page needs an invite field that sends `invite` with the session request. Once 1 to 4 exist, remove the basic-auth block from `Caddyfile`.

Limits that remain even then: a determined person with a valid code can still submit scripted traffic as a human. The sidecar index and revocation limit the damage; the report and manual review catch the rest. Say so when presenting the data.

Also open on the demo host: `POST /api/mandates` lets anyone mint a mandate, and decisions and the stream are readable by anyone. Both are demo data only. If that is not acceptable on a public URL, enable the `basic_auth` block in the demo site, or keep the demo off the internet and use the laptop.

## Laptop, no internet

```
deploy/laptop.sh prepare    # once, online: uv sync, npm ci, web build, browser
deploy/laptop.sh check      # before the show, no network needed
deploy/laptop.sh run        # http://127.0.0.1:8180, Ctrl-C stops it
deploy/laptop.sh run --fresh   # empty decision history, copies only the signing keys
```

The built web app has no external URLs (no CDN, fonts or analytics), and the API serves it, so one process is the whole demo. `make demo` runs two dev servers and needs the web dev tooling; `laptop.sh run` does not. Live agent runs call a model provider and so need internet, or a local OpenAI-compatible server (see `docs/DEMO.md`). `prepare` and `check` need `models/` and `eval/results.json` from the build machine; `check` says exactly what is missing.

If you want a `make` target, add this to the Makefile (not edited here): `demo-offline: ; deploy/laptop.sh run`.

## Checks run on this machine

- `bash -n` and `shellcheck` on all scripts: clean. `ruff` on `volunteer_report.py`: clean.
- `systemd-analyze verify` on all units: only the expected errors that `/opt/warrant/...` does not exist here.
- Dry run on 127.0.0.1:8196 with a temporary state directory, `WARRANT_COLLECT=1`, no model: health, SPA route, one volunteer session and payment, one line recorded, `volunteer_report.py` read it, `backup.sh` copied it with mode 600. Stopped afterwards.
- Not verified: `caddy validate` (Caddy is not installed here, so the Caddyfile is unchecked), any `systemctl` action, the demo instance with a trained model (no `models/` here), SSE through Caddy, the real `deploy.sh` build step.
