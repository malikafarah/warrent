# Warrant

Warrant checks that an AI agent using a bank stays inside the mandate its customer signed. For each session it says who is acting (human, scripted bot or LLM agent), gives a trust score from 0 to 100 with reasons, and recommends allow, step-up, hold or block. A valid signature does not make a payment safe: the signed mandate says what the agent may do, and Warrant checks what it actually does.

Built for Problem 2, Know Your Agent, at the Perfios x IIT Bombay Techfest hackathon 2026.

Status: this is the `rebuild` branch. No dataset, trained model or result file is committed, so every number has to be produced with the steps below. Selenium, Stagehand and Skyvern were promised in Round 1 and are not built. See the report, section 7, for the full list.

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
- Agents: `uv run python -m traffic.demo --model anthropic:<id> --max-cost 1 --price-in <$/Mtok> --price-out <$/Mtok>` opens one honest and one hijacked agent session. It calls a paid API. Add `--dry-run` first to see the estimate.
- Score a log by hand: `POST http://127.0.0.1:8180/score` with a session or `{"events": [...]}`. The routes are in [docs/CONTRACT.md](docs/CONTRACT.md).

## Reproduce every number

Numbers come from `eval/results.json` and `eval/RESULTS.md`, written by `make eval`. The pipeline is collect, build, train, evaluate. Collection is the only step that cannot be repeated from the repository alone, because it needs people and paid API keys.

1. Start the bank so it records sessions (same machine as `var/`):
   `WARRANT_COLLECT=1 uv run uvicorn warrant.api.main:app --port 8180`
2. Volunteers use `/volunteer`. Their sessions go to `var/volunteers.jsonl` only if they consent.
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

- Real human data is small. The true number of volunteers is in the report.
- Slow drain inside a mandate looks like honest instalments and is hard to detect.
- Agent sessions come from our own page and prompts, so results describe our generator, not a bank.
- Anthropic and an OpenAI-compatible gateway are paid or closed APIs, used only to generate agent sessions. Scoring, training and evaluation do not call them.
- Step-up codes are random and shown on a mock phone page (`/phone`), which has no login. It is not real authentication.
- Web Bot Auth verification is built, but no collected session uses it.
- PaySim is not used; customers and payment history are synthetic.
