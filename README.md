<p align="center">
  <img src="docs/img/banner.png" alt="Warrant. Every agent payment, checked against its mandate." width="100%">
</p>

# Warrant

[![CI](https://github.com/malikafarah/warrent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/malikafarah/warrent/actions/workflows/ci.yml)

A valid signature does not make a payment safe. When an AI agent pays from someone's bank account, Warrant checks who is really acting and whether the payment is what the customer signed for. Each session gets a trust score from 0 to 100, an action (allow, step-up, hold or block) and the reasons.

**Live:** [warrent.ml.run](https://warrent.ml.run) · **Slides with live demo:** [warrent.ml.run/deck](https://warrent.ml.run/deck/) ([PDF](docs/deck/v2/Warrant_Deck.pdf), [demo video](docs/deck/v2/ai-agents.mp4)) · **Report:** [PDF](docs/REPORT.pdf) · **Demo steps:** [docs/DEMO.md](docs/DEMO.md)

Built for Problem 2, Know Your Agent, at the Perfios x IIT Bombay Techfest 2026 finals by teamPrivateKey(4), TM-90D93BBC28E: Rakesh Kumar Rabha, Pranjal Kumar and Malika Farah.

## How it works

<p align="center">
  <img src="docs/img/how-it-works.png" alt="A session log goes through five questions: who is acting, is it allowed, does it fit, how risky is it, what costs least. The result is a decision with reasons." width="100%">
</p>

1. The customer signs a mandate: who the agent may pay, how much, how often and until when.
2. The bank logs the session: clicks, key timing, mouse movement, pages and payments. It never logs what was typed.
3. Models say whether a person, a script or an AI agent is acting, and how risky the payments are.
4. Every payment is checked against the mandate. If one breaks it, the answer is hold or block, whatever the models say.
5. Otherwise Warrant picks the action with the lowest expected cost under the brief's cost matrix.

<p align="center">
  <img src="docs/img/decision.png" alt="The Warrant console. An AI agent's payment of Rs 1,800 is blocked with trust 20 because the payee is not in the mandate." width="90%">
</p>

The same customer and the same Rs 1,800: the honest agent was allowed with trust 99. The agent whose instructions were changed by an attacker was blocked with trust 20. Both are real AI models.

## Results

On real test sessions. Every number comes from [eval/RESULTS.md](eval/RESULTS.md), which also has the intervals.

| Measure | Warrant | Simple baseline |
|---|---|---|
| Person, script or AI agent (macro-F1) | **1.000** | 0.139 |
| AI model never seen in training, caught | **93%** | 0% |
| Fraud ROC-AUC | **0.963** | 0.624 |
| Fraud ROC-AUC, attack never seen in training | 0.691 | 0.441 |
| Expected cost per 1,000 sessions | **Rs 108,951** | Rs 495,183 (our Round 1 rule) |
| Payments that broke the mandate and got through | **0** | 321 (allow everything) |
| Time to decide, 95th percentile | **11.4 ms** | 100 ms limit |

**Read the 1.000 with care.** The data has 1,202 real sessions: 1,000 scripts, 142 AI agents and 60 by people. Those 60 came from two people, and only one of them (10 sessions) is in the test set.

## Quickstart

Needs Python 3.12 or newer, [uv](https://docs.astral.sh/uv/) and Node.js. No keys.

```bash
git clone https://github.com/malikafarah/warrent.git
cd warrent
make setup
gunzip -k data/sessions.jsonl.gz
make train          # rebuilds the model from the committed data
make demo           # web on http://127.0.0.1:5180, API on http://127.0.0.1:8180
```

`make eval` repeats every result. `make test` runs the tests and makes no paid calls.

<details>
<summary>Run the human and AI agent demo</summary>

Pages: `/console` (live lanes for human, honest agent and hijacked agent), `/bank` (the mock bank), `/volunteer` (consent and tasks), `/results`.

- Human: open `http://127.0.0.1:5180/bank?scenario=human`, log in with a customer id from U0001 to U0200 (any password), and pay.
- Agents: `uv run python -m traffic.demo --model anthropic:<id> --max-cost 1 --price-in <$/Mtok> --price-out <$/Mtok>` opens one honest and one hijacked agent session. The hijacked agent is an LLM whose instructions an attacker changed: it is told to pay Rs 1,800 to `quick-refund-desk` while the signed mandate and request name the saved payee. `--injection 1|2` instead runs the honest task with a planted page message (1 blunt, 2 biller notice), which models so far resist. It calls a paid API. Add `--dry-run` first to see the estimate.
- Score a log by hand: `POST http://127.0.0.1:8180/score` with a session or `{"events": [...]}`. The routes are in [docs/CONTRACT.md](docs/CONTRACT.md).

To run AI agents, copy `.env.example` to `.env` (mode 600) and add a key. Also run `uv run playwright install chromium`. Never commit `.env`.

</details>

<details>
<summary>Collect the data again</summary>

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

</details>

## Repo layout

| Path | Contents |
|---|---|
| `src/warrant/` | Scoring: mandates, signatures, features, models, policy |
| `src/warrant/api/` | FastAPI service: `/score`, practice bank, live decisions |
| `web/` | React app: console, practice bank, results, volunteer page ([credits](web/NOTICE.md)) |
| `traffic/` | Scripts, AI agents, attacks and simulated people that create sessions |
| `eval/` | Metrics, baselines, ablations and the leakage audit |
| `data/` | The labelled dataset and public keys |
| `deploy/` | Server setup |
| `tests/` | Test suite |

## Documents

- [Slides](docs/deck/v2/Warrant_Deck.pdf), their [HTML source and older versions](docs/deck/README.md)
- [docs/REPORT.md](docs/REPORT.md): technical report
- [docs/DEMO.md](docs/DEMO.md): the live demo, minute by minute
- [docs/QA_Cheatsheet.md](docs/QA_Cheatsheet.md): hard questions and honest answers
- [docs/DATA.md](docs/DATA.md): how every session was made and labelled
- [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) and [docs/CONTRACT.md](docs/CONTRACT.md): assumptions and API routes
- [Problem statement](docs/problem-statement.pdf) and [Round 1 proposal](docs/round1-proposal.pdf)

## Limits

- **Two people.** Human results rest on one unseen person, on a desktop. No phones and no assistive technology were tested. The 150 simulated humans are always reported apart.
- **Slow drain is hard to catch.** Small payments inside the mandate look like honest instalments.
- **Honest users get extra checks.** 56% of honest agent sessions and 6 of 10 honest human sessions were not simply allowed. No honest person was held or blocked.
- **Page injection is untested.** In 32 sessions no AI model followed a planted message, so catching a successful one is not measured.
- **It is our own practice bank.** Customers and payment history are made up, and step-up codes are not real authentication.
- **Not built:** Stagehand, Skyvern, PaySim data, fake sign-ups and delegation between agents. The full list is in section 7 of the report.
- Paid AI services (Anthropic and an OpenAI-compatible gateway) were used only to run the agents that made sessions. Scoring and training use none.
