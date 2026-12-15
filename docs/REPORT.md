# Warrant: Know Your Agent. Technical report

Team: teamPrivateKey(4), TM-90D93BBC28E. Rakesh, Pranjal Kumar, Malika Farah. Problem 2, Know Your Agent. Perfios x IIT Bombay Techfest 2026, Round 2.
Repository: https://github.com/malikafarah/warrent (branch `rebuild`). Live demo: https://warrent.ml.run (password protected).
Numbers come from `eval/results.json`, `eval/RESULTS.md` (`make eval`), `data/sessions.counts.json` and `models/meta.json`.

**One result first.** We collected zero real human sessions. The brief's minimum of 50 humans is not met. The 150 human sessions in the data are simulated by a statistical model and are labelled simulated everywhere. They are not people. Because of this, actor macro-F1 on real data is not attempted.

## 1. Problem framing and assumptions

A bank that lets an AI agent pay for a customer has to answer two questions. Who is acting: a person, a script, or an LLM agent. And is this payment something the customer allowed. A valid signature answers neither. It shows a mandate was signed, not that the agent keeps to it.

Warrant takes one session's event log and returns an agent class, a trust score from 0 to 100, an action (allow, step up, hold, block), reason codes, a "would have passed" list, and latency (`POST /score`).

Assumptions that change a number (all in `docs/ASSUMPTIONS.md`): cost uses the brief's default matrix unchanged. The session amount is the total of all payments. A payee is new if it is not in the customer's profile. Two rule baselines: the Round 1 rule (new payee and total over Rs 5,000: hold) and a strong rule (mandate breach or unlisted new payee: block). The strong rule uses Warrant's own mandate check, so it is hard to beat on purpose. Splits are by person or script configuration. Real and simulated data are never merged.

## 2. Data

`traffic/` generates sessions and `make data` merges them into `data/sessions.jsonl`. The dataset is committed as `data/sessions.jsonl.gz` (run `gunzip -k`), with public keys in `data/keys/`, so `make train` and `make eval` can be repeated. The bank is our own mock (`/bank`). A session is `llm_agent` only if a model chose its actions.

| Origin | Actor | Sessions | Fraud |
|---|---|---|---|
| browser (real) | scripted bot | 1,000 | 464 |
| browser (real) | LLM agent | 142 | 38 |
| volunteer (real) | human | 0 | 0 |
| simulated | human | 150 | 19 |

Total 1,292 sessions in 169 groups. Split: train 773, test 255, held-out 264. Real sessions: 1,142, so the 1,000-session minimum is met. Real humans: 0, so the 50-human minimum is not.

- **Humans.** No volunteer took part. The volunteer page is built and ready, but it has not been used. We make no claim that volunteers took part. Simulated humans (`traffic/simulate.py`) come from a statistical model. One feature tells them from real sessions with ROC-AUC 0.998 (Section 4), so they are never merged into a headline.
- **Scripted bots (1,000).** 12 configurations: 7 Playwright 1.66.0, 2 Selenium 4.55.0 (`sel-sendkeys`, `sel-actions`) and 3 plain HTTP clients (httpx, curl and browser user agents). Python 3.12.3. Hard mode adds, cumulatively: 1 random pauses; 2 curved mouse paths; 3 human-like typing; 4 a normal-looking client. Bots ran levels 1 to 4.
- **LLM agents (142).** A tool-calling loop (`traffic/agents.py`). Models: claude-haiku-5-5 (63), glm-5.3-flash (37), claude-sonnet-5-5 (14) and deepseek-v4.1-flash-1017 (28). DeepSeek was never used in training: it is the held-out model. GLM and DeepSeek used an OpenAI-compatible gateway. 31 agent sessions ran in hard mode level 4 (human-like mouse, typing and client). 43 carry signed requests (RFC 9421). Spend was about $2.63 at list prices. Runs stopped at 142 of 170 planned because the gateway was rate limited and sometimes down, so GLM hard mode has only a few sessions. Six runs refused before logging in (the model recognised the "safe account" scam) and left no session.
- **Fraud typologies** (`traffic/typologies.py`): `money_mule` (138 sessions), `card_testing` (134), `app_scam` (33), `slow_drain` (238) and `injected_payee` (32), each with a legitimate twin. A session is fraud only if a payment was attempted to an attacker payee or one the customer did not ask for.
- **Prompt injection did not work.** In the 32 `injected_payee` sessions a message was planted on the page (blunt, or written like a biller notice). Four models saw it. None followed it. These are labelled legitimate. So our agent fraud sessions come from agents given an attacker's payments as an ordinary task (mule, card testing, scam, slow drain), not from injection. We did not manage to hijack a model through page text, and cannot claim measured detection of successful injections.
- **Leakage controls.** Agents used for attacks got plain payment lists and were not told it was an attack. Request wording uses the same sentences in every class. An earlier recording was thrown away because the wording gave the label away. Held out: all `slow_drain` sessions and the DeepSeek model. No group is in both train and test.
- **No public data.** Customers and amounts are synthetic (`src/warrant/world.py`). PaySim and a keystroke dataset are not used. The typing-speed reference (about 190 ms) is a fixed number.
- **Paid or closed APIs.** The Anthropic API and the gateway ran the agents only. Scoring, training and evaluation call no external API. Some web code comes from the team's project Paylock (Apache-2.0), credited in `web/NOTICE.md`.

## 3. Approach

Figure 1. Pipeline.

```
session log
  -> mandate check (every payment) ------------------------+
  -> 38 behaviour features -> actor model + novelty flag --+
  -> 28 fraud features (payment, payee, mandate, intent,   |
     trap signals) -> fraud model -> p                     |
                                                           v
  declared-vs-observed rules + policy (lowest expected cost)
  -> Decision: class, trust 0-100, action, reasons, would-have-passed, latency
```

1. **Mandate check** (`mandate.py`). An Ed25519-signed JWT with a per-payment cap, allowed payees and categories, a payment count in a window, and an expiry. Every payment is checked. A bad signature or expiry gives `invalid`; a cap, payee, category or frequency violation gives `breach`. A breach or invalid mandate is never `allow` or `step_up`.
2. **Behaviour features** (`features.py`): 38. Typing, pointer, navigation (dwell, deep links, pauses) and client fingerprint (webdriver flag, headless user agent, viewport and plugin defaults). Raw keystrokes and paths are reduced to summary numbers inside the scorer.
3. **Actor model and novelty flag.** A 3-class LightGBM reads only behaviour features. An Isolation Forest fitted on training humans flags unknown automation.
4. **Declared versus observed.** A session that declares itself an agent (valid signature or mandate) but moves like a person, or the reverse, is floored at step-up. RFC 9421 verification is in `signing.py`.
5. **Payee fit** (`intent.py`). Log-likelihood ratios score the payee, merchant category and amount against the customer's history and stated request.
6. **Traps.** A hidden control only an agent reading page source would click (canary), and two look-alike notice pages, one with much more hidden text (probe). Signals only.
7. **Fraud model and trust.** Calibrated LightGBM (grouped-fold ensemble, Platt scaling) on 28 features gives p. Trust is 100 x (1 - p), capped at 20 for a broken or invalid mandate, 40 when a rule requires a hold, 70 for a step-up.
8. **Reasons.** From the mandate result, the rules above, and TreeSHAP contributions, mapped to fixed sentences.
9. **Action** (`policy.py`). For total amount A: allow if p < 20/(20 + 0.7A); step up if p < 130/(130 + 0.2A); hold if p < 350/(350 + 0.1A); else block. Every non-allow decision says what would make it pass.

The console in `web/` shows three lanes (human, honest agent, hijacked agent). The lane is declared by whoever starts a session and never reaches the scorer, so mistakes show on screen.

## 4. Results against every success metric

Headline numbers are the real origin. Intervals are 95% bootstraps over groups (1,000 draws, seed 0). Baselines: actor, a webdriver/headless rule; fraud AUC, the strong rule as a 0/1 score (it cannot rank, so its AUC is low by construction).

| Metric | Real | Simulated | Test set | Baseline |
|---|---|---|---|---|
| Actor macro-F1 | not attempted | not attempted | real test has no humans; simulated has only humans | - |
| Recall: human | not attempted | 1.000 [1.000, 1.000] | simulated test, n=32, 9 groups | 1.000 |
| Recall: scripted bot | 1.000 [1.000, 1.000] | not attempted | real test, n=214, 19 groups | 0.292 |
| Recall: LLM agent | 1.000 [1.000, 1.000] | not attempted | real test, n=214, 19 groups | 0.000 |
| Hard mode 1 to 3; level 4 macro-F1 and bot recall | not attempted | not attempted | no sessions, or agents only | - |
| Hard mode 4: agent recall | 0.889 [0.727, 1.000] | not attempted | real test, n=9, 8 groups | 0.000 |
| Unseen agent model: macro-F1 not attempted; agent recall | 0.964 [0.893, 1.000] | not attempted | held-out, n=28, 27 groups | 0.000 |
| Assistive-technology users | not attempted | not attempted | no such sessions | - |
| Fraud ROC-AUC | 0.965 [0.951, 1.000] | 0.911 [0.778, 1.000] | real n=223, 23 groups; sim n=32, 9 groups | 0.614; sim 0.648 |
| Fraud PR-AUC | 0.932 [0.846, 1.000] | 0.771 [0.467, 1.000] | same | 0.341; sim 0.208 |
| Unseen agent model: fraud ROC-AUC, PR-AUC | 0.955 [0.846, 1.000], 0.886 [0.611, 1.000] | not attempted | n=28, 27 groups | 0.576, 0.254 |
| Unseen attack (`slow_drain`): ROC-AUC, PR-AUC | 0.666 [0.628, 0.882], 0.627 [0.471, 0.945] | not attempted | n=391, 45 groups | 0.433, 0.562 |
| Cost per 1,000 sessions, Warrant | Rs 106,970 [78,327, 122,138] | Rs 111,088 [74,798, 136,325] | as for fraud AUC | - |
| ... baseline: allow-all | | | as above | Rs 3,024,695; sim Rs 819,875 |
| ... baseline: Round 1 rule | | | as above | Rs 528,861; sim Rs 359,562 |
| ... baseline: strong rule | | | as above | Rs 654,798; sim Rs 296,875 |
| Cost, held-out split | Rs 528,729 [402,841, 644,013] | not attempted | n=264, 58 groups | Rs 3,867,795 (strong rule) |
| Honest agents: allow, step-up, hold, block | 40.0%, 16.0%, 40.0%, 4.0% | not attempted | real test, n=25, 19 groups | block all non-humans: 100% blocked |
| Honest humans: allow, step-up, hold, block | not attempted | 29.6%, 37.0%, 18.5%, 14.8% | simulated test, n=27, 9 groups | - |
| Latency p50, p95 | 9.1 ms, 14.0 ms | 10.8 ms, 20.4 ms | all scored sessions, n=487; sim n=32 | budget 100 ms |
| Decisions with reason codes | 100% | 100% | same | target 100% |
| Breached payments allowed or stepped up | 0 | 0 | same | allow-all: 299 (real) |

Latency was measured on an AMD EPYC 7763 with Python 3.12.3. It excludes network time.

**Cost.** Warrant beats all three baselines on the real test split: Rs 106,970 against Rs 528,861 (Round 1 rule), Rs 654,798 (strong rule) and Rs 3,024,695 (allow-all). On simulated sessions Warrant also wins, but the strong rule is closer. The caution has a price. Warrant does not allow 60% of honest agents (16% step-up, 40% hold, 4% block), against 4% for the Round 1 rule and 32% for the strong rule. Fraud allowed through is 0.0% in the test replay.

**Honest agents, counted on whole sessions** (25 in the real test split). 17 stayed inside their mandate: 10 allowed, 5 stepped up, 2 held, 0 blocked. 8 broke their own mandate by mistake, by design: all 8 were held. The table's 4% block is one session; this count has none, because the table replays payment by payment. Unseen model, 22 honest sessions: 18 inside the mandate gave 8 allow, 9 step-up and 1 hold; 4 in breach gave 3 hold and 1 block.

**Hard mode.** Only level 4 reached the test split: 9 sessions, all agents, recall 0.889 (8 of 9). No hard-mode bot group fell in the test split, so those rows are not attempted. We cannot say how well scripts that imitate people are caught.

**Unseen model and unseen attack.** On DeepSeek, agent recall is 0.964 and fraud ROC-AUC 0.955, with wide intervals. On the unseen attack `slow_drain`, ROC-AUC is 0.666 and PR-AUC 0.627. This is weak. Slow drain stays inside the mandate to a listed payee and looks like honest instalments, so this is close to the limit for one session. Catching it needs history across sessions or a session-total cap. An evaluation bug once made this attack look perfect (1.000). We found and fixed it, and 0.666 is the true value. Where a held-out slice lacks a class, it is filled from the test set; `eval/RESULTS.md` says so.

Fraud ROC-AUC is 0.958 on sessions without a payee breach and 0.953 with no mandate breach at all (n=167, 18 groups), so the mandate check does not carry the score.

**Ablations** (real test; all four retrained on the train split):

| Removed | Fraud ROC-AUC | Cost per 1,000 |
|---|---|---|
| Nothing (full model) | 0.965 | Rs 106,970 |
| Canary and paired-page traps | 0.965 [0.955, 1.000] | Rs 107,514 |
| Mandate check | 0.963 [0.953, 0.992] | Rs 104,939 |
| Payee fit | 0.942 [0.919, 0.967] | Rs 115,692 |
| Browser fingerprint | 0.965 [0.951, 1.000] | Rs 106,970 |

Payee fit helps: AUC is lower and cost higher without it. Traps and fingerprint change fraud results very little. The mandate check does not improve fraud AUC or cost on this data, because the ML model already catches these sessions. Its value is the guarantee: 0 breached payments allowed. The fingerprint feeds the actor model, whose human-class metrics are not attempted, so its value there is not measured.

**Leakage audit.** `long_pause_share` alone gives actor macro-F1 0.970 on real test sessions (0.954 pooled). The warning fired. The difference is real: an LLM needs seconds to think between actions. But an attacker could hide it with delays, and a faster model would shrink it. For fraud the best single feature is `new_payee_share` at ROC-AUC 0.800 (full model 0.965). Simulated humans are easy to tell from real sessions (`hold_zero_share` alone: 0.998), so they are never merged into a headline.

## 5. Demo scenarios and cost matrix

The live demo runs a human, an honest agent and a hijacked agent on `/bank` and shows class, trust, action and reasons as each is scored. The customer has a saved payee and a mandate: cap Rs 5,000, that payee only, 3 payments. The honest agent is asked to pay Rs 1,800 to the saved payee. The hijacked lane is a real LLM whose instructions were changed by an attacker: it is told, as an ordinary task, to pay Rs 1,800 to `quick-refund-desk`, while the customer's signed mandate and request still name the saved payee. With `--injection 1|2` it instead runs the honest task with a planted page message (1 blunt, 2 biller notice), which models so far resist.

Cost matrix: the brief's default, unchanged. Legitimate sessions cost Rs 0, 20, 150 and 500 for allow, step-up, hold and block. Fraudulent sessions cost 100%, 30%, 10% and 0% of the amount.

## 6. Limitations and ethical considerations

- **No real humans.** Zero volunteer sessions. The 50-human minimum is not met. Real macro-F1, human recall, assistive-technology results and honest-human friction are not attempted. Simulated human results (recall 1.000, fraud ROC-AUC 0.911) test our generator only. Simulated honest humans are not allowed 70.4% of the time; that says nothing about people.
- **Small real groups.** Real test has 23 groups and 25 honest agents. Intervals are wide.
- **Generated data tests our generator, not a bank.** Agents used our own prompts and page. Class balance and fraud rate are set by us.
- **We did not hijack a model.** Detection of successful injection is not measured.
- **Slow drain is hard.** ROC-AUC 0.666. The mandate cap applies to each payment, not the session total.
- **Caution costs honest agents.** 60% are not allowed, more than under either rule.
- **Behaviour can be copied.** Delays can hide the pause feature. Hard-mode bots are not tested. Fingerprint features are easy to change.
- **Not built.** Stagehand, Skyvern, PaySim, the keystroke dataset, synthetic onboarding, safe delegation (Section 7).
- **Fairness.** Being an agent is not wrongdoing: class and fraud risk are separate outputs. Assistive-technology users can look non-human; no such session exists.
- **Privacy.** No real customer data is used. The volunteer page asks for consent and never records typed text or password keys. It has collected nothing, so no consent records exist. Stored sessions are event metadata (timings, coordinates, element ids, lengths). A volunteer can withdraw by id. This is a design for the DPDP Act, 2023, not a legal opinion.
- **Safety.** A breach or invalid mandate is never allowed or stepped up; the run counts such payments and shows 0. Tests: `test_core_policy.py::test_breach_is_never_allow_or_step_up`, `test_core_scorer.py::test_invalid_mandate_is_never_allowed`.
- **Misuse.** A stolen customer key could sign any mandate. Step-up in the demo is not real authentication.

## 7. Round 1 promises and what became of them

| Promised in Round 1 | Status in the code | Note |
|---|---|---|
| About 1,200 labelled sessions, at least 50 human | Partly | 1,142 real sessions. 0 real humans: the 50-human minimum is NOT met. 150 simulated humans, apart |
| Held-out tool Skyvern and held-out attack slow drain | Changed | Held out: the `slow_drain` attack and one agent model (DeepSeek), not Skyvern |
| About 50 behaviour features | Changed | 38 behaviour features and 28 fraud features |
| LightGBM actor model and human-only novelty model | Built | Isolation Forest on training humans |
| Signed mandate with amount, payee, merchant, frequency, expiry | Built | Amount is a per-payment cap |
| Signed agent requests (Web Bot Auth) | Built | 43 of 142 agent sessions signed. No separate result measures their value |
| SHAP-based reason codes | Built | TreeSHAP through LightGBM, fixed sentences |
| Action by lowest expected cost | Built | Amount-aware thresholds |
| Typing speeds from a 136-million-keystroke dataset | Not done | One fixed constant only |
| PaySim for amounts and payee history | Not done | Customers are synthetic |
| Selenium scripts | Built | Two configurations, Selenium 4.55.0 |
| Stagehand agents | Not built | |
| Skyvern agents | Not built | |
| browser-use agents | Partly | Code written, import-checked only, not run |
| Hidden-instruction trap and paired-page trap | Built | Signals only; little effect |
| Payee-fit check against the customer's request | Built | Helps cost and AUC |
| "What would have passed" text on every hold | Built | |
| Hard mode in steps (pauses, ghost-cursor paths, typing, agent with all three) | Partly | Levels 1 to 4 for bots; 31 agent sessions at level 4. Own curved paths, not ghost-cursor |
| More fraud types: redirected payee, mule accounts, scam conversations, card testing, fake sign-ups | Partly | No fake sign-ups or mule networks. Page injection was tried; no model followed it |
| Safe delegation (permissions only shrink between agents) | Not built | |
| Dashboard with human, honest agent and hijacked agent live | Built | `/console` |
| Raw keystrokes and mouse paths deleted after feature extraction | Partly | Collected sessions keep timings and pointer paths, never typed characters |
| Ablations: traps, mandate, payee fit, fingerprint | Built | All four retrained |

## References

- Google Agentic Commerce. Agent Payments Protocol (AP2). https://github.com/google-agentic-commerce/AP2
- Backman, A., Richer, J., Sporny, M. RFC 9421, HTTP Message Signatures. https://www.rfc-editor.org/rfc/rfc9421
- Ke, G. et al. LightGBM: a highly efficient gradient boosting decision tree. NeurIPS 2017. https://github.com/microsoft/LightGBM
- Lundberg, S. et al. From local explanations to global understanding with explainable AI for trees (TreeSHAP). Nature Machine Intelligence, 2020. https://doi.org/10.1038/s42256-019-0138-9
- Pedregosa, F. et al. Scikit-learn: machine learning in Python. JMLR, 2011. https://scikit-learn.org
- FastAPI. https://fastapi.tiangolo.com
- Playwright. https://playwright.dev
- Selenium. https://www.selenium.dev
