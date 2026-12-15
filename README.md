# Warrant

Warrant checks that an AI agent using a bank stays inside the mandate its customer signed. For each session it says who is acting (human, scripted bot or LLM agent), gives a trust score from 0 to 100 with reasons, and recommends allow, step-up, hold or block. A valid signature does not make a payment safe: the signed mandate says what the agent may do, and Warrant checks what it actually does.

Built for Problem 2, Know Your Agent, at the Perfios x IIT Bombay Techfest hackathon 2026.

Team: teamPrivateKey(4), TM-90D93BBC28E (Rakesh, Pranjal Kumar, Malika Farah). Live demo: https://warrent.ml.run (password protected).

Status: the dataset (`data/sessions.jsonl.gz`) and result files (`eval/results.json`, `eval/RESULTS.md`) are committed. The trained models are not: `gunzip -k data/sessions.jsonl.gz && make train` rebuilds them.

**The real human data is 60 sessions from 2 people.** Both brief minimums are met on real data: 1,202 real sessions (1,000 scripted bots, 142 LLM agents, 60 humans) and 60 humans. The 60 were collected on our volunteer page after a consent tick. The 2 people are team members or helpers, not independent or representative. One person (50 sessions) is in train and the other (10 sessions) is in test, so human recall is measured on one person never seen in training. All 60 sessions are honest; there is no real coached or scammed human. The 150 simulated humans are separate and never merged into a headline. Total 1,352 sessions.

Stagehand, Skyvern, PaySim, a keystroke dataset, synthetic onboarding and safe delegation are not built. Selenium is built. See the report, section 7, for the full list.

## Setup

Needs Python 3.12 or newer, [uv](https://docs.astral.sh/uv/), and Node.js with npm.

```
make setup          # uv sync --group dev --group traffic, then npm ci in web/
```

For the browser bots, also run `uv run playwright install chromium`.

Copy `.env.example` to `.env` (mode 600) only if you will run LLM agents. It holds `ANTHROPIC_API_KEY`, `GATEWAY_BASE_URL` and `GATEWAY_API_KEY`. Never commit `.env`.

## Run the demo

The demo needs a trained model, so `make demo` trains one first if `models/meta.json` is missing. That needs `data/sessions.jsonl` (next section).

```
make demo           # API on http://127.0.0.1:8180, web on http://127.0.0.1:5180
```

Pages: `/console` (live lanes for human, honest agent and hijacked agent), `/bank` (the mock bank), `/volunteer` (consent and tasks), `/results`.

- Human: open `http://127.0.0.1:5180/bank?scenario=human`, log in with a customer id from U0001 to U0200 (any password), and pay.
- Agents: `uv run python -m traffic.demo --model anthropic:<id> --max-cost 1 --price-in <$/Mtok> --price-out <$/Mtok>` opens one honest and one hijacked agent session. The hijacked agent is an LLM whose instructions an attacker changed: it is told to pay Rs 1,800 to `quick-refund-desk` while the signed mandate and request name the saved payee. `--injection 1|2` instead runs the honest task with a planted page message (1 blunt, 2 biller notice), which models so far resist. It calls a paid API. Add `--dry-run` first to see the estimate.
- Score a log by hand: `POST http://127.0.0.1:8180/score` with a session or `{"events": [...]}`. The routes are in [docs/CONTRACT.md](docs/CONTRACT.md).

## Reproduce every number

Numbers come from `eval/results.json` and `eval/RESULTS.md`, written by `make eval`. The pipeline is collect, build, train, evaluate. Collection is the only step that cannot be repeated from the repository alone, because it needs paid API keys.

1. Start the bank so it records sessions (same machine as `var/`):
   `WARRANT_COLLECT=1 uv run uvicorn warrant.api.main:app --port 8180`
2. Volunteers use `/volunteer`. Their sessions go to `var/volunteers.jsonl` only if they consent. The submitted data holds 60 sessions from 2 people.
3. Scripted bots (free): `uv run python -m traffic.collect --n 1000 --seed 1 --concurrency 4`
4. LLM agents (paid, hard cost cap): `uv run python -m traffic.collect --n 0 --seed 2 --agent-model <provider:id> --agent-n 40 --max-cost <$> --price-in <$/Mtok> --price-out <$/Mtok>`. Providers are `anthropic` and `gateway` (OpenAI-compatible). Set `AGENT_HELDOUT_MODEL` for the unseen model. Check the cost first with `uv run python -m traffic.agents --model <provider:id> --dry-run --price-in .. --price-out ..`.
5. Optional simulated humans, reported apart: `uv run python -m traffic.simulate --n 300 --seed 3`
6. `make data` merges everything into `data/sessions.jsonl` and prints counts against the brief's minimums.
7. `make train` writes `models/`. `make eval` writes `eval/results.json` and `eval/RESULTS.md` (`BOOT=1000` sets bootstrap draws). Seeds are fixed.

The collected dataset is committed compressed. Run `gunzip -k data/sessions.jsonl.gz`, then step 7 repeats the training and the results with `data/keys/` (public keys only). Details and the full command list are in [docs/DATA.md](docs/DATA.md).

Tests and lint: `make test` (ruff, pytest, web typecheck and tests). Tests use a fake bank and a scripted fake model; they make no paid calls.

## Layout

| Path | What |
|---|---|
| `src/warrant/` | scoring core: `mandate.py` (signed mandates), `signing.py` (RFC 9421), `features.py`, `intent.py`, `policy.py`, `scorer.py`, `train.py`, `world.py` (synthetic customers), `contract.py` (types) |
| `src/warrant/api/` | FastAPI service on port 8180: `/score`, mock bank routes, decisions, stream, results |
| `traffic/` | data generation: Playwright bots, HTTP bots, LLM agents, typologies, simulated humans, `build.py` |
| `eval/` | metrics, baselines, ablations, leakage audit; writes `results.json` and `RESULTS.md` |
| `web/` | React app: mock bank, console, results, volunteer page. Reused components are credited in [web/NOTICE.md](web/NOTICE.md) |
| `docs/` | `REPORT.md`, `SLIDES.md`, `ASSUMPTIONS.md`, `CONTRACT.md`, `DATA.md` |
| `tests/` | pytest suite |

## Limits

- Real human data is 60 sessions from 2 people, both on desktop Edge, no phones. The test split has 10 sessions from one person, so human recall 1.000 and actor macro-F1 1.000 (n=199, 20 groups) rest on one unseen person and are not a claim for people in general. Its interval is not meaningful for people. Needs more people. Simulated humans are never merged into a headline.
- Slow drain inside a mandate looks like honest instalments. Fraud ROC-AUC on this unseen attack is 0.691.
- No model followed a planted page message (32 sessions, 4 models), so we cannot claim measured detection of successful prompt injection.
- Warrant's caution costs honest agents and people: 56% of honest agents and 60% of honest human sessions (6 of 10, one person) in the real test split are not allowed. The Round 1 rule stops 10% of honest humans and the strong rule 20%.
- Bot and agent sessions come from our own page and prompts, and the humans are 2 people on our mock bank, so results describe our generator, not a bank.
- Anthropic and an OpenAI-compatible gateway are paid or closed APIs, used only to generate agent sessions. Scoring, training and evaluation do not call them.
- Step-up codes are random and shown on a mock phone page (`/phone`), which has no login. It is not real authentication.
- 43 of 142 agent sessions carry signed requests (RFC 9421). No separate result measures what signatures add.
- PaySim is not used; customers and payment history are synthetic.
- Headline numbers (real test split): fraud ROC-AUC 0.963, cost Rs 108,951 per 1,000 sessions against Rs 495,183 for the Round 1 rule, latency p50 7.7 ms. See `eval/RESULTS.md`.
