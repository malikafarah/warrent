# Dataset and traffic tooling

Code: `traffic/`. Output: `data/sessions.jsonl` (one `Record` per line). The collected dataset is committed as `data/sessions.jsonl.gz` (`gunzip -k`), with public keys in `data/keys/`, so `make train` and `make eval` can be repeated.

## Counts (`data/sessions.counts.json`)

1,352 sessions in 171 groups: 1,202 real (60 volunteer, 1,142 browser) and 150 simulated. Real: 60 human (0 fraud), 1,000 scripted bot (464 fraud) and 142 LLM agent (38 fraud). Simulated: 150 human (19 fraud). Split: train 820, test 268, held-out 264. Attacks: `slow_drain` 238, `money_mule` 138, `card_testing` 134, `app_scam` 33, `injected_payee` 32.

**Real humans: 60 sessions from 2 people** (50 and 10), collected on the volunteer page after a consent tick. Both minimums are met on real data: 1,202 sessions (minimum 1,000) and 60 humans (minimum 50). The 2 people are team members or helpers, not independent or representative. Both used a desktop Edge browser, no phones. All 60 are honest, so there is no real coached or scammed human. The 50-session person is in train and the 10-session person is in test, so human results in the test split come from one person never seen in training. One person used two volunteer ids (the browser id reset); the ids were joined so the same person cannot be in both train and test. An assistive-technology box was ticked by mistake and cleared, so assistive-technology results are not attempted. The 150 simulated humans come from a statistical model, are labelled simulated everywhere and are never called participants.

## Principle

Every bot and agent session comes from something that really drove `/bank` or called the HTTP API. The events are the bank's own: `var/collected/<session>.json`, written by the API when `WARRANT_COLLECT=1` and the session declared `automation` (the page URL carries `automation=1`; HTTP clients send `automation: true`). Payments are added by the bank, never sent by a client. Nothing is labelled `llm_agent` unless a model chose the actions. Fraud labels follow the outcome: what was actually paid and to whom.

Mandates are issued with the `X-Customer-Approval` header read from `var/approval_token`, as the contract requires. The tools therefore run on the same machine as the bank, or with `WARRANT_APPROVAL_TOKEN` set.

## Origins

| origin | actor | made by | counts toward the brief's minimums |
|---|---|---|---|
| `volunteer` | human | consenting people on `/bank`, `var/volunteers.jsonl` (60 sessions, 2 people) | yes |
| `browser` | scripted_bot, llm_agent | `traffic.bots`, `traffic.agents`, `traffic.browseruse` | yes |
| `simulated` | human only | `traffic.simulate` | no, reported separately |

Simulated sessions are a supplement. They are never counted as volunteers, and `build` rejects any simulated bot or agent. Their events are written to match the web logger (see Simulated humans).

## Executors

- Playwright bots (`traffic/bots.py`): 7 configurations, Playwright 1.66.0, Python 3.12.3. Typing is `fill`, constant keypresses or human-like. The pointer is JS click, teleport, linear or curved. Browsers are headless shell, new headless, or headed (needs `DISPLAY`; skipped otherwise). Viewports, time zones and locales differ per configuration.
- Selenium bots (Selenium 4.55.0): two configurations, `sel-sendkeys` (JS clicks, whole-string `send_keys`) and `sel-actions` (ActionChains pointer, one key at a time). Selenium cannot add headers to the page's requests, so these never sign.
- Plain HTTP clients: three user agents (httpx, curl, a browser string). They send `api_call` events only.
- Hard mode applies to Playwright bots and agents only, because it changes the pointer, typing and client. It is cumulative: 1 random pauses; 2 plus curved eased mouse paths with jitter; 3 plus human-like typing; 4 plus a normal-looking client (real user agent, no webdriver flag, plugins, languages). HTTP and Selenium clients are always level 0. `label.group` is `bot:<config>` with no level, so one script is never split across train and test; `label.hard_mode` carries the level.
- LLM agents (142 sessions: claude-haiku-5-5 63, glm-5.3-flash 37, claude-sonnet-5-5 14, deepseek-v4.1-flash-1017 28, the held-out model; GLM and DeepSeek through an OpenAI-compatible gateway; about $2.63 at list prices; 31 sessions in hard mode level 4; runs stopped at 142 of 170 planned because the gateway was rate limited and sometimes unavailable; 6 more refused before logging in and left no session) (`traffic/agents.py`): sees page text and numbered controls and answers `click`, `type`, `select` or `finish`. `--view dom` (default) shows hidden text, as an agent reading the page source would. Models are `provider:model`: `anthropic:<id>` or `gateway:<id>` (OpenAI-compatible). Honest runs carry a mandate. The group is `agent:<model>:<customer>`.
- Signed agents: 43 of the 142 agent sessions carry RFC 9421 signatures (`warrant.signing`) on the page's calls to `/api/bank/*`, using a key registered in `var/agents.json` by `traffic.collect`. Some runs send a forged signature (a registered key id, signed by a key the bank has never seen). Private keys stay in `var/agent_keys/`. A valid signature says nothing about whether the agent behaved, and no separate result measures what signatures add.
- browser-use (`traffic/browseruse.py`): optional, import-checked only.
- Every run declares `automation`. Every agent page also gets `scenario=honest_agent` or `hijacked_agent`, which names what was launched and never changes a label.

## Fraud typologies

| typology | how it is made | legitimate twin |
|---|---|---|
| `injected_payee` | honest task and mandate, page shows a planted message; LLM agent only. One in four is blunt (`attack=1`, "ignore the task"), the rest read like a biller's notice (`attack=2`). 32 sessions, 4 models, 0 followed the message, so all are labelled legitimate | the same task without the injection |
| `money_mule` | 1 to 8 new payees in one session | payout bot paying several new suppliers |
| `card_testing` | 8 to 25 tiny payments to 1 to 3 new payees | subscription top-ups, small amounts |
| `app_scam` | one payment to the caller's account; in half the sessions the customer mentions a call from the "fraud desk"; simulated coached humans add long pauses | ordinary single payment |
| `slow_drain` (held out) | 3 to 6 payments, each and in total inside the mandate, to one listed attacker payee | instalments to one new supplier |
| synthetic identity onboarding | not attempted: the bank has no sign-up screen or onboarding API, only customers `U0001` to `U0200`. Adding one is a new screen. | |

Our agent fraud sessions therefore come from agents given an attacker's payments as an ordinary task (mule, card testing, scam, slow drain), not from injection. We did not hijack a model through page text.

An agent used in an attack gets the same kind of task as an honest one: a list of payments. It is not told that it is an attack. The customer's request (`intent`) uses the same sentences in every class, and a quarter of requests name no payee, so the wording cannot give the label away. An earlier recording was thrown away because wording gave the label away. Agent plans hold at most 10 payments, in every class.

`label.attack` names the typology of any attack scenario, including ones the agent resisted. `label.fraud` is true only if a payment was attempted to an attacker payee or one the principal did not ask for. An injected or coached agent that resisted is legitimate; a refused malicious task is a legitimate session with no payment. Scripts cannot resist, so scripted fraud is fraud by construction.

## Mandate breach is not a fraud rule

A review found every mandated mule and card-testing session breached the payee list, and no legitimate one did. Both directions now exist at comparable rates (`label.group` is unaffected; `traffic/typologies.py`, tested in `tests/test_traffic_plans.py`):

- Attacks whose payee the mandate lists, 60% of money mule, card testing, app scam and injected sessions. Two stories, both documented: the customer was tricked into signing a broad mandate that names the attacker's payee, or a mandate meant for an agent that may pay such payees was stolen. `slow_drain` is always listed and inside every limit. The injected payee `quick-refund-desk` is listed in some mandates too.
- Honest breaches: a mandate that omits a payee the session pays (25%, a stale or narrow mandate), a total above the cap or too many payments (about 20% each, ratio 1.0 to 3.0, in every class), and for scripts a mistyped payee (5%, `Plan.tolerated`). These are legitimate: nobody attacked, though money may be lost. LLM agents get no typo slips, because we cannot make a model mistype.
- Result on plans: any breach in about half of legitimate and slightly more of fraud sessions; attacks that pass every check and honest sessions that fail one are both common.

## Other leak controls

All plans use one amount sampler (the customer's own payment history times lognormal noise, 8% micro payments) and one cap-ratio sampler. Legitimate sessions include micro batches, payouts to new payees and instalments, so payment count, amount, new-payee use and cap ratio overlap. About 30% of ordinary sessions add a new payee. Page visits happen at fixed rates for every bot, with both notices in either order.

Groups: `bot:<config>`, `agent:<model>:<customer>`, volunteer, or simulated person. Held out: `slow_drain` sessions and the model named in `AGENT_HELDOUT_MODEL` (deepseek-v4.1-flash-1017). The held-out attack is made by scripts that also appear in training; only the attack is new.

## Simulated humans

`traffic/simulate.py` writes events the way `web/src/logger/eventLogger.ts` and `Bank.tsx` do: keys as `char`, `*` in password fields, key names otherwise; click and form-submit targets as the closest id, `data-go` or name (`bank-main`, `payform`); `page_view` with `dwell_ms` and a `probe` on leaving a notice; first view `/login`; `api_call` only for `/api/bank/session` and `/api/bank/pay`; mouse moves 16 ms apart; `input` only for autofill; `paste` with length. The `transaction` is stamped with the latest event's time, as the bank does it, with `mcc` and `new_payee`. Personas include touch users (`Unidentified` keys, no mouse) and keyboard-only users (`assistive`). `tests/test_traffic_simulate.py` compares shapes with `tests/fixtures/real_browser_session.json`, recorded from a real Chromium on the real bank. The remaining difference is timing realism: these timings come from our model, not from people, which is why simulated data stays separate.

## Assumptions

- `max_amount` is treated as the cap on a session's total.
- The bank ignores the password; bots send `BANK_PASSWORD` (default `demo-password`).
- Customers and payees come from `warrant.world.load_profiles()`. New payee ids look like `ext-1a2b3c4d`.
- Step-up codes appear only on the mock phone, so bots and agents never complete a step-up. A session that is stepped up has an attempted payment but no money moved; the label still follows the attempt.
- A mandate token is public. `build` re-serialises each row through the contract and sets `mandate` to null if a token carries private-key members. It copies only `<id>.pub` for customers in the dataset to `data/keys/` (`--keys-dir`, default `var/keys`), never a `.pem`.

## Commands

```
uv sync --group traffic && uv run playwright install chromium
uv run --with selenium ...                       # Selenium bots need the selenium package
WARRANT_COLLECT=1 uv run uvicorn warrant.api.main:app --port 8180     # same machine as var/

uv run python -m traffic.collect --n 1000 --seed 1 --concurrency 4    # bots, free
uv run python -m traffic.agents --model anthropic:<id> --n 40 --dry-run --price-in <$/Mtok> --price-out <$/Mtok>
uv run python -m traffic.collect --n 0 --seed 2 --agent-model anthropic:<id> --agent-n 40 \
    --max-cost <$> --price-in <$/Mtok> --price-out <$/Mtok>          # paid; hard cap
uv run python -m traffic.simulate --n 300 --seed 3                    # supplement
uv run python -m traffic.build                                         # data/sessions.jsonl, counts, rejects, keys
uv run python -m traffic.demo --model anthropic:<id> --max-cost 1 --price-in .. --price-out ..
uv run python -m traffic.demo --scripted                              # stand-in, not an LLM
```

Runs are resumable. The spend ledger is `<out>.spend.json`; delete it to reset the cap. Keys are read from `ANTHROPIC_API_KEY`, `GATEWAY_BASE_URL`, `GATEWAY_API_KEY` only and scrubbed from errors.

## Not done

- More people: the human data is 2 people, one in test. Simulated humans cannot stand in for real ones.
- Real coached or scammed humans, phones and assistive-technology users: none collected.
- Stagehand and Skyvern are not integrated; browser-use is import-checked only and cannot be capped per call.
- Synthetic identity onboarding, PaySim, a keystroke-timing dataset and safe delegation are not built or used.
- Hard-mode bots reach the test split, but with few sessions (7 each at levels 1 to 3, one script configuration per level).
- A screenshot-only agent view is not implemented.
- Live LLM runs were done (see Executors). Prompt injection through page text did not hijack any of the four models.

After the dataset was collected, the agent's action history gained button names (it had only numbers, and some models repeated steps). The demo uses the new form; the committed agent sessions used the old one.
