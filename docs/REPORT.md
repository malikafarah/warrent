# Warrant: Know Your Agent. Technical report

Team: teamPrivateKey(4), TM-90D93BBC28E. Rakesh, Pranjal Kumar, Malika Farah. Problem 2, Know Your Agent. Perfios x IIT Bombay Techfest 2026, Round 2.
Repository: https://github.com/malikafarah/warrent (branch `main`). Live demo: https://warrent.ml.run (password protected).
Numbers come from `eval/results.json`, `eval/RESULTS.md` (`make eval`), `data/sessions.counts.json` and `models/meta.json`.

**One result first.** We have 60 real human sessions from 2 people, so the brief's minimums are met (1,202 real sessions, 60 humans). But it is two people. One (50 sessions) is in train and the other (10 sessions) is in test. Human recall 1.000 is 10 of 10 sessions from one person the model never saw, and its interval says nothing about people. The 2 people are team members or helpers, not independent or representative. All 60 sessions are honest. We need more people. The 150 simulated humans stay separate and are labelled simulated everywhere.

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
| volunteer (real) | human | 60 | 0 |
| simulated | human | 150 | 19 |

Total 1,352 sessions in 171 groups. Split: train 820, test 268, held-out 264. Real sessions: 1,202 (1,000 scripts, 142 agents, 60 humans), so the 1,000-session minimum is met. Real humans: 60, so the 50-human minimum is met, from 2 people.

- **Humans.** 60 sessions from 2 people (50 and 10), collected on our volunteer page after a consent tick. Both used a desktop Edge browser, no phones. All are honest: there is no real coached or scammed human. One person used two volunteer ids (the browser id reset); we joined them so the same person cannot be in both train and test. An assistive-technology box was ticked by mistake and cleared, so assistive-technology results are not attempted. Simulated humans (`traffic/simulate.py`) come from a statistical model. One feature tells them from real humans with ROC-AUC 1.000 (Section 4), so they are never merged into a headline.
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
| Actor macro-F1 | 1.000 [1.000, 1.000] | not attempted | real test, no hard mode, n=199, 20 groups; humans are one person | 0.139; sim: needs all three classes |
| Recall: human | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | real as above (10 sessions, one person); sim test n=28, 8 groups | 1.000 |
| Recall: scripted bot | 1.000 [1.000, 1.000] | not attempted | real test, n=199, 20 groups | 0.188 |
| Recall: LLM agent | 1.000 [1.000, 1.000] | not attempted | real test, n=199, 20 groups | 0.000 |
| Hard mode 1 to 3: bot recall | 0.714 (5 of 7), 1.000, 1.000 | not attempted | real test, n=7 each, one script configuration each; macro-F1 not attempted | 1.000 |
| Hard mode 4: macro-F1; bot recall; agent recall | not attempted; 1.000 [1.000, 1.000]; 0.889 [0.727, 1.000] | not attempted | real test, n=20 (11 bots, 9 agents), 9 groups; no humans, so no macro-F1 | 0.000 |
| Unseen agent model: macro-F1; agent recall | 0.971 [0.929, 1.000]; 0.929 [0.821, 1.000] | not attempted | real, n=208, 31 groups; held-out n=28, 27 groups | 0.136; 0.000 |
| Assistive-technology users | not attempted | not attempted | no such sessions | - |
| Fraud ROC-AUC | 0.963 [0.938, 1.000] | 0.969 [0.848, 1.000] | real n=240, 24 groups; sim n=28, 8 groups | 0.624; sim 0.625 |
| Fraud PR-AUC | 0.923 [0.810, 1.000] | 0.893 [0.582, 1.000] | same | 0.330; sim 0.182 |
| Unseen agent model: fraud ROC-AUC, PR-AUC | 0.970 [0.869, 1.000], 0.933 [0.722, 1.000] | not attempted | n=28, 27 groups | 0.576, 0.254 |
| Unseen attack (`slow_drain`): ROC-AUC, PR-AUC | 0.691 [0.651, 0.886], 0.623 [0.475, 0.937] | not attempted | n=407, 46 groups | 0.441, 0.542 |
| Cost per 1,000 sessions, Warrant | Rs 108,951 [64,854, 133,313] | Rs 93,136 [49,493, 133,077] | as for fraud AUC | - |
| ... baseline: allow-all | | | as above | Rs 2,838,100; sim Rs 526,643 |
| ... baseline: Round 1 rule | | | as above | Rs 495,183; sim Rs 244,000 |
| ... baseline: strong rule | | | as above | Rs 890,962; sim Rs 321,429 |
| Cost, held-out split | Rs 602,655 [466,849, 733,085] | not attempted | n=264, 58 groups | Rs 3,867,795 (strong rule) |
| Honest agents: allow, step-up, hold, block | 44.0%, 16.0%, 36.0%, 4.0% | not attempted | real test, n=25, 19 groups | block all non-humans: 100% blocked |
| Honest humans: allow, step-up, hold, block | 40.0%, 60.0%, 0.0%, 0.0% (one person) | 20.8%, 54.2%, 12.5%, 12.5% | real n=10, 1 group; sim n=24, 8 groups | allow-all: 100% allowed |
| Latency p50, p95 | 7.7 ms, 11.4 ms | 11.2 ms, 14.3 ms | all scored sessions, n=504; sim n=28 | budget 100 ms |
| Decisions with reason codes | 100% | 100% | same | target 100% |
| Breached payments allowed or stepped up | 0 | 0 | same | allow-all: 321 (real) |

Latency was measured on an AMD EPYC 7763 with Python 3.12.3. It excludes network time.

**Cost.** Warrant beats all three baselines on the real test split: Rs 108,951 against Rs 495,183 (Round 1 rule), Rs 890,962 (strong rule) and Rs 2,838,100 (allow-all). On simulated sessions Warrant also wins. The caution has a price. Warrant does not allow 56% of honest agents (16% step-up, 36% hold, 4% block), against 4% for the Round 1 rule and 32% for the strong rule. For honest humans it is 60% (6 of 10 sessions, one person), against 10% and 20%. Friction is the weak point. Fraud allowed through is 0.0% in the test replay.

**Honest agents, counted on whole sessions** (25 in the real test split). 17 stayed inside their mandate: 11 allowed, 5 stepped up, 1 held, 0 blocked (16 of 17 allowed or stepped up). 8 broke their own mandate by mistake, by design: all 8 were held. The table's 4% block is one session; this count has none, because the table replays payment by payment. **Honest humans** (10 sessions, one person): 4 allowed, 6 stepped up, 0 held, 0 blocked. Unseen model, 22 honest sessions: 18 inside the mandate gave 8 allow, 9 step-up and 1 hold; 4 in breach gave 3 hold and 1 block.

**Hard mode.** Hard-mode bots now reach the test split, but with few sessions. Levels 1 to 3 have 7 sessions each, and each level is one script configuration, so one group: bot recall 0.714 (5 of 7) at level 1 and 1.000 at levels 2 and 3. Level 4 has 20 sessions in 9 groups: bot recall 1.000 (11 bots), agent recall 0.889 (8 of 9). Macro-F1 is not attempted at any level, because no human sits in these slices. Read these as small samples, not as proof that imitating scripts are caught.

**Unseen model and unseen attack.** On DeepSeek, agent recall is 0.929, actor macro-F1 0.971 and fraud ROC-AUC 0.970, with wide intervals. On the unseen attack `slow_drain`, ROC-AUC is 0.691 and PR-AUC 0.623. This is weak. Slow drain stays inside the mandate to a listed payee and looks like honest instalments, so this is close to the limit for one session. Catching it needs history across sessions or a session-total cap. An evaluation bug once made this attack look perfect (1.000). We found and fixed it, and 0.691 is the true value. Where a held-out slice lacks a class, it is filled from the test set; `eval/RESULTS.md` says so.

Fraud ROC-AUC is 0.953 on sessions without a payee breach and 0.948 with no mandate breach at all (n=182, 19 groups), so the mandate check does not carry the score.

**Actor macro-F1 1.000, with caution.** It is measured on n=199 sessions in 20 groups, but the classes separate easily and the 10 human sessions are one person. Treat it as "no failure seen", not as a rate to expect.

**Ablations** (real test; all four retrained on the train split):

| Removed | Fraud ROC-AUC | Cost per 1,000 |
|---|---|---|
| Nothing (full model) | 0.963 | Rs 108,951 |
| Canary and paired-page traps | 0.960 [0.931, 1.000] | Rs 111,672 |
| Mandate check | 0.959 [0.933, 1.000] | Rs 106,275 |
| Payee fit | 0.945 [0.925, 0.970] | Rs 118,458 |
| Browser fingerprint | 0.963 [0.938, 1.000] | Rs 109,035 |

Payee fit helps: AUC is lower and cost higher without it. Traps and fingerprint change fraud results very little. The mandate check does not improve fraud AUC, and cost is slightly lower without it (Rs 106,275 against Rs 108,951), because the ML model already catches these sessions. Its value is the guarantee: 0 breached payments allowed. The fingerprint matters for the actor model: without it actor macro-F1 falls from 1.000 to 0.981.

**Leakage audit.** `long_pause_share` alone gives actor macro-F1 0.686 on real test sessions (0.857 pooled). With real humans added it was 0.970 before. The gap between agents and scripts is real: an LLM needs seconds to think between actions. But an attacker could hide it with delays, and a faster model would shrink it. For fraud the best single feature is `intent_llr_min` at ROC-AUC 0.807 (full model 0.963). Simulated sessions are easy to tell from real ones (`mouse_speed` alone: 0.996), and simulated humans from real humans (`mouse_jerk` alone: 1.000). The audit warns on both, so simulated humans are never merged into a headline.

## 5. Demo scenarios and cost matrix

The live demo runs a human, an honest agent and a hijacked agent on `/bank` and shows class, trust, action and reasons as each is scored. The customer has a saved payee and a mandate: cap Rs 5,000, that payee only, 3 payments. The honest agent is asked to pay Rs 1,800 to the saved payee. The hijacked lane is a real LLM whose instructions were changed by an attacker: it is told, as an ordinary task, to pay Rs 1,800 to `quick-refund-desk`, while the customer's signed mandate and request still name the saved payee. With `--injection 1|2` it instead runs the honest task with a planted page message (1 blunt, 2 biller notice), which models so far resist.

Cost matrix: the brief's default, unchanged. Legitimate sessions cost Rs 0, 20, 150 and 500 for allow, step-up, hold and block. Fraudulent sessions cost 100%, 30%, 10% and 0% of the amount.

## 6. Limitations and ethical considerations

- **Only 2 people.** The real human data is 60 sessions from 2 people, who are team members or helpers. One is in train, one in test. Human recall 1.000 (10 of 10) and actor macro-F1 1.000 come from one unseen person, so their bootstrap interval is meaningless for people (one group). All humans are honest: no real coached or scammed human, so human fraud is untested. Desktop Edge only, no phones. Assistive-technology results are not attempted. This is the main limitation; it needs more people. Simulated human results (recall 1.000, fraud ROC-AUC 0.969) test our generator only.
- **Small real groups.** Real test has 24 groups, 25 honest agents and 10 honest human sessions from one person. Intervals are wide.
- **Generated data tests our generator, not a bank.** Agents used our own prompts and page. Class balance and fraud rate are set by us.
- **We did not hijack a model.** Detection of successful injection is not measured.
- **Slow drain is hard.** ROC-AUC 0.691. The mandate cap applies to each payment, not the session total.
- **Caution costs honest agents and people.** 56% of honest agents and 60% of honest human sessions are not allowed, more than under either rule. This is the weak point.
- **Behaviour can be copied.** Delays can hide the pause feature. Hard-mode bots are in the test split but only a few sessions, one script configuration per level at levels 1 to 3. Fingerprint features are easy to change.
- **Not built.** Stagehand, Skyvern, PaySim, the keystroke dataset, synthetic onboarding, safe delegation (Section 7).
- **Fairness.** Being an agent is not wrongdoing: class and fraud risk are separate outputs. Assistive-technology users can look non-human; no such session exists (one box was ticked by mistake and cleared).
- **Privacy.** No real customer data is used. The volunteer page asks for consent and never records typed text or password keys. Each of the 60 sessions followed a consent tick. Stored sessions are event metadata (timings, coordinates, element ids, lengths). A volunteer can withdraw by id. This is a design for the DPDP Act, 2023, not a legal opinion.
- **Safety.** A breach or invalid mandate is never allowed or stepped up; the run counts such payments and shows 0. Tests: `test_core_policy.py::test_breach_is_never_allow_or_step_up`, `test_core_scorer.py::test_invalid_mandate_is_never_allowed`.
- **Misuse.** A stolen customer key could sign any mandate. Step-up in the demo is not real authentication.

## 7. Round 1 promises and what became of them

| Promised in Round 1 | Status in the code | Note |
|---|---|---|
| About 1,200 labelled sessions, at least 50 human | Built | 1,202 real sessions, 60 human from 2 people: both minimums met, but it needs more people. 150 simulated humans, apart |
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
| Hard mode in steps (pauses, ghost-cursor paths, typing, agent with all three) | Partly | Levels 1 to 4 for bots; 31 agent sessions at level 4; all levels reach the test split, with small n. Own curved paths, not ghost-cursor |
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
