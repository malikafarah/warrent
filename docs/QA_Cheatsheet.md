# Warrant: judge Q&A cheat sheet (Finals, Know Your Agent)

Numbers: `eval/results.md` on branch `main` (synthetic stand-in data plus 10 real browser sessions). Baselines: `docs/baselines_main_branch.py`, same split.

## The three answers to have ready
**1. "Your scores look perfect. Is the data too easy?"**
Yes. We ran a plain logistic regression on the same features and split: it also gets detection F1 1.000, fraud ROC/PR 0.980/0.912 on seen attacks (ours 0.990/0.964), and 1.000/1.000 on the held-out slow drain (ours 0.988/0.897). On our synthetic data the methods cannot be told apart, so the numbers show the pipeline works, not that it beats a simple model. The test that matters is real volunteer and real LLM-agent sessions, which we are collecting.

**2. "84% of honest agents still get friction."**
Most of that is the cheap ₹20 step-up, not a block: Block-all-agents stops 100% of honest agents, Warrant 84% mostly at step-up, and lets 0 fraud through. It is our biggest weakness. Next step is better calibration for honest large payments.

**3. "Show a bot being blocked live."**
Use the console replay scenarios (Human Allow 98, Honest agent Hold 96, Hijacked Block 8). Say that models were trained on the earlier bank layout and we are retraining on current-bank sessions; a plain Playwright bot on the new bank is labelled "scripted bot" but is not yet always blocked.

## Data and rigour
| Question | Answer |
|---|---|
| Real human sessions? | State the exact number. The brief needs >=50; the consented volunteer flow is partly built. Do not round up. |
| What is held out? | Tool: Skyvern. Attack: slow drain (many small in-mandate payments to a new payee). Neither is in training; splits are grouped so one person or script never spans train and test. |
| How were LLM-agent sessions labelled? | By outcome: fraud only if the agent actually paid a non-mandated payee. A hijacked agent that resisted is legitimate. |
| Leakage from our own generator? | Possible, same authors wrote generator and features. That is why we report baselines and mark everything synthetic. |
| Why do traps/fingerprint ablations show no gain? | They are redundant with other features on synthetic data. They target agents the model has not seen; we cannot prove that yet. |
| Hard mode? | Four stages of an agent imitating a human; F1 1.000 but n is 7-11 per level, and no baseline was run. |

## Model and design
| Question | Answer |
|---|---|
| Why a mandate check plus ML? | A signed permission is a policy fact, not a probability. A breach is never allowed whatever the model says. A valid signature does not make a payment safe, so intent fit and behaviour are scored too. |
| Hijacked agent with a valid mandate? | Caught if the payee, amount or merchant type leave the mandate, or intent fit says the payee is unlikely. Hard case is slow drain inside the mandate: PR-AUC 0.897, the weakest number. |
| Why calibrated probabilities? | The cost-optimal cut-offs (allow if p < 20/(20+0.7A) etc.) only make sense if p is a probability. |
| Can fingerprints be spoofed? | Partly. No single signal decides. |
| What does "Trust 96 but Hold" mean? | Trust is behavioural. At Rs 21,782 even a 4% risk costs more than a review, so the cost-optimal action is Hold. |
| Cost matrix | Legit: 0/20/150/500 for allow/step-up/hold/block. Fraud: 100%/30%/10%/0 of amount. Same risk gets stricter treatment as amount grows. |

## Scale and ops
| Question | Answer |
|---|---|
| Scale? | Stateless scoring, Redis for sessions and replay protection, Postgres for decisions, horizontal scaling behind a proxy. Not load-tested. |
| 100 ms budget? | Measured scoring path on a laptop CPU: p50 18.4 ms, p95 24.3 ms, excluding network. Models are warmed at startup. |
| Real-world validity? | Mock bank only; no real customer data. Web Bot Auth signatures are checked for presence, not verified. |

## Responsible design
| Question | Answer |
|---|---|
| Assistive-tech users? | Labelled and reported separately; agent type and fraud risk are separate outputs. We have few such sessions: say so. |
| DPDP / consent? | Only engineered features are scored; raw events in a short-lived cache, not stored with decisions; volunteers give written consent; data pseudonymous and git-ignored. |
| LLM agent safety? | Sandbox with only click/type/select tools; OpenRouter is a paid API, declared in the report. |
| Appeal? | Step-up and hold exist for that; every decision shows ranked reasons and what would pass. |

## Not covered (say before they ask)
Synthetic-identity onboarding; verifying RFC 9421 signatures; hard-mode baseline; delegation chains.
