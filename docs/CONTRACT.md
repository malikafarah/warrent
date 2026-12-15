# Contract

`src/warrant/contract.py` holds the types. This page holds the function signatures and HTTP routes.

## Scoring core (`src/warrant/`, pure Python, no web imports)

| Module | Interface |
|---|---|
| `world.py` | `load_profiles() -> dict[str, Profile]`, built deterministically from a seed: customers `U0001` to `U0200` |
| `mandate.py` | `KeyStore(dir)` with `.private(user_id)`, `.public(user_id)` (validates the id, never creates a key on read; `public` needs only `<id>.pub`), `.create(user_id)`; `issue(keys, user_id, *, max_amount, payees, mccs, max_txn, window_s, ttl_s, now) -> str`; `Ledger` protocol with `count(jti, since_s) -> int` and `record(jti, session_id, n, now_s)`; `MemoryLedger`; `check(session, keys, ledger, now_s) -> MandateResult` |
| `signing.py` | RFC 9421 with Ed25519: `sign(...) -> dict[str, str]` headers, `verify(method, authority, path, headers, directory) -> Signature` |
| `policy.py` | `COST`, `cost(action, amount, fraud)`, `thresholds(amount)`, `decide(p, amount, *, breach) -> Action`, `max_amount(action, p)` |
| `intent.py` | `IntentFit(profiles)`, `.score(profile, intent, payment) -> dict[str, float]` |
| `features.py` | `behaviour(session) -> dict[str, float]`, `risk(session, profile, mandate, fit) -> dict[str, float]` |
| `train.py` | `python -m warrant.train` writes `models/`; `split(records) -> (train, test, heldout)` grouped by `label.group` |
| `scorer.py` | `Scorer(model_dir, profiles, keys, ledger)`, `.score(session, now_s=None, *, ablate=()) -> Decision`; no side effects |

Rules:
- The actor model reads only `behaviour`. The fraud model reads `risk` plus a short documented list of behaviour signals (canary, probe ratio, coached-session pauses). Counts such as number of clicks or pages are not fraud features.
- Every payment in a session is checked. `amount` is their total, so a small last payment cannot hide a large earlier one.
- A breach or an invalid mandate is never `allow` or `step_up`.
- Trust is 100(1 - p). A hard rule caps it: 20 for a broken or invalid mandate, 40 when a rule requires a hold, 70 when a rule requires a step-up. `fraud_p` is always the model's own estimate.
- `score` never writes. The bank records mandate use only after a payment goes through.
- Frequency is counted across sessions through the ledger.
- Feature code may not depend on the gap between a payment and the event before it: the bank stamps a payment with the last event's time. Pauses are measured between user events.
- Undeclared automation (no valid mandate or verified signature) paying a payee new to the customer is at least `hold`, so leaving out the mandate never gives a better result than breaking it.
- `label.group` is the base script configuration (`bot:<config>`), without the hard-mode level, so the same script is never in both train and test.

## HTTP (`src/warrant/api/`, port 8180)

| Route | Body and result |
|---|---|
| `POST /score` | a `Session`, or `{"events": [...]}` in the brief's flat form; returns `Decision` (by alias). `POST /api/score` is the same |
| `POST /api/bank/session` | `{user_id, client, mandate?, intent?, scenario?, automation?: bool, volunteer?: {pid, consent, assistive}}` -> `{session_id, profile: {user_id, name, balance, payees: [{id, name, mcc}]}}` |
| `POST /api/bank/events` | `{session_id, events}` -> `{count}` |
| `POST /api/bank/pay` | `{session_id, payee, amount, events}` -> `Decision`; only `allow` pays |
| `POST /api/bank/step-up` | `{session_id, code}` -> `{paid}`. The code is random, single use, and only shown on the customer's phone |
| `GET /api/phone/{user_id}` | `{messages: [{session_id, code, payee, amount, created_at}]}`, the mock customer phone, shown at `/phone`. Never linked from or mentioned on `/bank` with its code |
| `POST /api/mandates` | needs header `X-Customer-Approval`, the token in `var/approval_token` (created on first start, mode 600). It stands for the customer approving on their own device, so an agent on the bank page cannot issue its own mandate. `{user_id, max_amount, payees, mccs, max_txn, window_s, ttl_s}` -> `{token, jti, expires_at}` |
| `GET /api/decisions?limit&cursor&action&actor` | `{items: [DecisionRow], next_cursor}`; row is `Decision` plus `created_at`, `user_id`, `user_agent`, `scenario` |
| `GET /api/decisions/{session_id}` | one row |
| `GET /api/stats` | `{total, by_action, by_class, p50_ms, p95_ms}` |
| `GET /api/stream` | server-sent events, `event: decision`, data is a `DecisionRow` |
| `GET /api/results` | `eval/results.json` |
| `GET /api/health` | `{status, model_loaded}` |

The client can never set `signature`; the API overwrites it. Nothing is recorded unless the session has volunteer consent or declares `automation`. The flag is never given to the scorer. Volunteer sessions are written to `var/volunteers.jsonl` as `Record` lines only when consent is true and `WARRANT_COLLECT=1`.

## Mock bank page (`/bank`)

Automation relies on these ids; do not rename them: `#username #password #login #payee #amount #pay #newpayee #addpayee #assistant-verify #decision`. Navigation uses `[data-go="/home|/transfer|/payees/add|/notice/A|/notice/B|/statements"]`. When scored, `#decision` has `data-action` and `data-session`. `window.__warrantSession` is the session id. Query parameters: `mandate`, `intent`, `scenario`, `volunteer`, `automation=1` (declares a bot or agent run to the recorder only), and `attack=1`, which shows the planted injection.

`scenario` is `human`, `honest_agent` or `hijacked_agent`. It is declared by whoever starts the session, is shown on the live demo lanes next to the decision, and never reaches the scorer. This keeps Warrant's mistakes visible.

## Results (`eval/results.json`)

`{generated_at, dataset: {counts by origin, actor, fraud}, metrics: [{id, name, value, test_set, baseline, status: "measured" | "not attempted"}], tables: {...}}`. Real and simulated sessions are never merged into one number.
