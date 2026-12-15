# Warrant: checking that an AI agent's behaviour stays within its mandate

Know Your Agent · Perfios × IIT Bombay Techfest 2026. Implements Figure 1 of the Round 1 proposal.

```
session.json ─► features (~60) ─► detector: 3-class LightGBM + human-only IsolationForest ─┐
            ├─► mandate check (Ed25519 JWT: cap · payees · MCC · frequency · expiry · jti) ─┤─► policy ─► {class, trust,
            ├─► intent-fit (log-likelihood ratio of payee / MCC / amount given intent) ──────┤   (cost-     action, reasons,
            └─► fraud model (calibrated LightGBM) ─► trust = 100(1−p) + SHAP reasons ────────┘   optimal)   would_pass, ms}
```

## Build it step by step

| Step | File | What it does | Owner |
|---|---|---|---|
| 1 | `warrant/schema.py` | The `session.json` contract everything reads | all |
| 2 | `warrant/mandate.py` | Customer signs a mandate (Ed25519 JWT); hard-rule check + "what would pass" | Malika |
| 3 | `warrant/world.py`, `warrant/generate.py` | Synthetic stand-in traffic: humans, bots, honest/hijacked agents, hard mode 1–4, held-out skyvern + slow-drain | Pranjal |
| 4 | `warrant/features.py` | ~60 features: typing rhythm, bigram speed-up, teleport clicks, path smoothness, fills, navigation, probes, fingerprint, payment | Pranjal / Malika |
| 5 | `warrant/intent.py` | Intent-fit: does the payee fit what the customer asked for? | Malika |
| 6 | `warrant/train.py` | Trains detector, novelty model, calibrated fraud model; grouped split | Malika |
| 7 | `warrant/scorer.py` | Whole scoring path, reason codes, "do the pieces agree", would-pass | Malika |
| 8 | `warrant/policy.py` | Cost-optimal allow / step-up / hold / block; mandate breach never allowed | Malika |
| 9 | `eval/evaluate.py` → `eval/results.md` | Every metric in §8 of the proposal + ablations | Malika |
| 10 | `api/` (FastAPI, Postgres, Redis) + `web/` (Next.js, TypeScript, Tailwind, shadcn/ui, next-intl) | `POST /api/score`, mock bank with event logger + canary + paired-page probe, live console over WebSocket; en/hi/es/ar (RTL) and 6 display currencies | Rakesh |
| 11 | `bots/playwright_bot.py`, `bots/collect.py`, `bots/openrouter_agent.py` (LLM agents via OpenRouter) | Real browser traffic: plain bot, human-like bot, agent-like; real LLM agents with browser-use | Rakesh / Pranjal |
| 12 | `tests/test_rules.py` | Safety rules as tests (breach never allowed, forged mandate rejected, policy is cost-optimal) | all |

## Run it

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python -m playwright install chromium        # skip if a browser is already installed; else set CHROMIUM_PATH
python -m warrant.generate                   # 1. synthetic sessions + demo customer keys (not in git) -> data/
cp .env.example .env                         # fill in what you need (OpenRouter key, Postgres password)
uvicorn api.main:app --port 8000             # 2. needs a trained model: run step 4 once first if models/ is empty
(cd web && npm install && npm run build && npm start)   # 2b. frontend on :3000, proxies /api to :8000
python bots/collect.py --n 8                 # 3. real browser sessions        -> data/real.jsonl
python -m warrant.train                      # 4. train on synthetic + real    -> models/warrant.pkl
python -m eval.evaluate                      # 5. metrics                      -> eval/results.md
python -m pytest -q tests                    # 6. safety rules
```
Open <http://localhost:3000/bank> (mock bank) and <http://localhost:3000/console> (live console); API docs at <http://localhost:8000/docs>. Score any session:
`curl -X POST localhost:8000/score -H 'Content-Type: application/json' -d @session.json`.

Note: demo customer signing keys (`models/keys/`), generated data and the trained model are not in git.
Step 1 recreates the keys and data together; `data/real.jsonl` (real browser sessions) is kept in git.

## Status: what is real and what still has to be done

- **Synthetic data is a stand-in.** Detection scores on it are near perfect because the generator encodes our own
  assumptions. The first real Playwright bot was classified *human* until real sessions were added to training (the
  logged fingerprint and navigation differed from the generator). **Headline numbers must come from real sessions.**
- **To do (data):** ≥50 consenting volunteers on `/bank` (label as `human`, group by person; include screen-reader
  and voice-control users); real browser-use / Stagehand / Skyvern runs with `bots/run_llm_agent.py` (needs an LLM API key);
  replace `world.py` histories with PaySim rows.
- **To do (features):** Web Bot Auth / RFC 9421 signatures are only checked for *presence*, not verified;
  intent→MCC uses keywords.
- **Cost table** in `warrant/policy.py` matches the brief's default matrix (verified against the problem statement).
- **Finding:** under this cost table an honest ₹5,000 payment is allowed only if p < 0.6%, so with ~800 training sessions
  most honest agent payments above ~₹2,000 get a step-up (cheap, ₹20). More data and better calibration lower this.
  Honest agents paying a genuinely *new* payee are the main false-positive case.
- **Privacy:** the live demo stores raw events in `data/live/` for debugging; in production keep only features (DPDP).
- **Retrain on the new frontend:** the first real sessions were collected on the earlier HTML bank. Recollect with `bots/collect.py` (set `WARRANT_KEEP_RAW=1` for the API) and retrain before quoting numbers.
