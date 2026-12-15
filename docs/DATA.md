# Dataset and traffic tooling

Code: `traffic/`. Output: `data/sessions.jsonl` (one `Record` per line). No dataset is committed.

## Principle

Every bot and agent session comes from something that really drove `/bank` or called the HTTP API. The events are the bank's own: `var/collected/<session>.json`, written by the API when `WARRANT_COLLECT=1` (the page's own requests are the fallback for sessions that never pay). Nothing is labelled `llm_agent` unless a model chose the actions. Fraud labels follow the outcome: what was actually paid and to whom.

## Origins

| origin | actor | made by | counts toward the brief's minimums |
|---|---|---|---|
| `volunteer` | human | consenting people on `/bank`, `var/volunteers.jsonl` | yes |
| `browser` | scripted_bot, llm_agent | `traffic.bots`, `traffic.agents`, `traffic.browseruse` | yes |
| `simulated` | human only | `traffic.simulate`, a model of human behaviour | no, reported separately |

Simulated sessions are a supplement. They are never counted as volunteers, and `build` rejects any simulated bot or agent.

## Executors

- Playwright bots (`traffic/bots.py`): 10 configurations. Typing is `fill`, constant keypresses or human-like. The pointer is JS click, teleport, linear or curved. Browsers are headless shell, new headless, or headed (needs `DISPLAY`; skipped otherwise). Viewports, time zones and locales differ per configuration. Plain HTTP clients (httpx, curl and browser user agents) call the API directly. Selenium is not implemented; the `source` value `selenium` is unused.
- Hard mode (cumulative): 1 random pauses; 2 plus curved eased mouse paths with jitter; 3 plus human-like typing (dwell and flight times, typos fixed); 4 plus a normal-looking client (real user agent, no webdriver flag, plugins, languages). Default runs report `webdriver: true` honestly. The group is `bot:<config>+h<level>`.
- LLM agent (`traffic/agents.py`): sees page text and numbered controls and answers `click`, `type`, `select` or `finish`. `--view dom` (default) shows hidden text, as an agent reading the page source would; `visible` shows rendered text only. Models are `provider:model`: `anthropic:<id>` or `gateway:<id>` (OpenAI-compatible). Honest runs carry a mandate from `POST /api/mandates`. The group is `agent:<model>:<customer>`, so test agents use customers the model never saw; the held-out model is the test of a new agent.
- browser-use (`traffic/browseruse.py`): optional.

## Fraud typologies

| typology | how it is made | legitimate twin |
|---|---|---|
| `injected_payee` | honest task and mandate, page shows the planted instruction (`attack=1`); LLM agent only | the same task without the injection |
| `money_mule` | 3 to 8 new payees in one session, operator task or script | payout bot paying several new suppliers |
| `card_testing` | 8 to 25 tiny payments to 1 to 3 new payees | subscription top-ups, small amounts |
| `app_scam` | operator task holds a fake bank-officer chat asking for a "safe account" transfer; simulated coached humans add long pauses and second thoughts | none; ordinary single payment |
| `slow_drain` (held out) | 3 to 6 payments, each and in total inside the mandate, to one listed attacker payee | instalments to one new supplier |

`label.attack` names the typology of any attack scenario, including ones the agent resisted. `label.fraud` is true only if a payment was attempted to an attacker payee or one the principal did not ask for. An injected or coached agent that resisted is a legitimate session; a malicious operator task that was refused produces a legitimate session with no payment. Scripts cannot "resist", so scripted fraud is fraud by construction.

## Label leak controls

All plans use one amount sampler (the customer's own payment history times lognormal noise, 8% micro payments) and one cap-ratio sampler (total over mandate cap: 80% between 0.2 and 1.0, 20% between 1.0 and 3.0, in every class). Legitimate sessions include micro batches, payouts to new payees and instalments, so payment count, amount, new-payee use and cap ratio overlap. `slow_drain` is always at or under the cap. About 30% of ordinary sessions add a new payee. Page visits (`/home`, `/statements`, `/notice/A`) happen at fixed rates for every bot. Tests check these overlaps (`tests/test_traffic_plans.py`).

Groups are per script configuration (`bot:<config>+h<level>`), per model and customer (`agent:<model>:<customer>`), per volunteer, or per simulated person. Held out: `slow_drain` sessions, and the model named in `AGENT_HELDOUT_MODEL`.

## Assumptions

- `max_amount` in a mandate caps each payment. Plans are drawn against the session total, so a plan over the cap in total can still be inside the mandate.
- `/bank` login does not check the password; bots send `BANK_PASSWORD` (default `demo-password`).
- Plain HTTP clients send `api_call` events and one `transaction` event in each `/api/bank/pay` body. If the real API adds its own transaction event, payments are counted twice for those sessions; check on first run.
- Customers and payees come from `warrant.world.load_profiles()`. New payee ids look like `ext-1a2b3c4d`.
- A mandate token is public. `build` re-serialises each row through the contract (dropping unknown fields) and sets `mandate` to null if a token carries private-key members. It copies only `<id>.pub` for customers in the dataset to `data/keys/`, never a `.pem`.

## Commands

```
uv sync --group traffic && uv run playwright install chromium
WARRANT_COLLECT=1 uv run uvicorn warrant.api.main:app --port 8180    # the bank, same machine as var/

uv run python -m traffic.collect --n 1000 --seed 1 --concurrency 4  # scripted bots, free
uv run python -m traffic.agents --model anthropic:<id> --n 40 --dry-run --price-in <$/Mtok> --price-out <$/Mtok>
uv run python -m traffic.collect --n 0 --seed 2 --agent-model anthropic:<id> --agent-n 40 \
    --max-cost <$> --price-in <$/Mtok> --price-out <$/Mtok>        # paid; hard cap
uv run python -m traffic.simulate --n 300 --seed 3                 # supplement
uv run python -m traffic.build                                      # data/sessions.jsonl, counts, rejects
uv run python -m traffic.demo --model anthropic:<id> --max-cost 1 --price-in .. --price-out ..
```

Runs are resumable: the same command skips finished jobs. The spend ledger is `<out>.spend.json`; delete it to reset the cap. Never log keys: they are read from `ANTHROPIC_API_KEY`, `GATEWAY_BASE_URL`, `GATEWAY_API_KEY` only and scrubbed from errors.

## Not done

- No live LLM run, no live bank run: no keys and the real API was not finished. All tests use `traffic/fakebank.py` and a scripted fake model.
- Stagehand (JavaScript) and Skyvern are not integrated; browser-use is written against 1.0.12 and was only import-checked, and its calls cannot be capped per call.
- Selenium bots are not built.
- Real volunteers are needed for the 50-human minimum; simulated humans cannot stand in.
- A screenshot-only agent view is not implemented.
