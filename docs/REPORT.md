# Warrant: Know Your Agent. Technical report

Team: TODO team name and members. Problem 2, Know Your Agent. Perfios x IIT Bombay Techfest 2026, Round 2.
Repository: TODO URL. Commit: TODO hash. Every number below comes from `eval/results.json` and `eval/RESULTS.md`, produced by `make eval` (see README). No number is quoted from memory or from a trial run. Each `TODO` must be replaced before submission.

Length budget: 6 pages at 10.5 pt, two figures at most. Delete this paragraph and the `TODO` markers at the end.

## 1. Problem framing and assumptions

A bank that lets an AI agent pay for a customer has to answer two questions. Who is acting: a person, a script, or an LLM agent. And is this payment something the customer allowed. A valid signature answers neither. It shows that a customer once signed a mandate, not that the agent now keeps to it. A hijacked agent can carry a correct signature and still pay the wrong payee.

Warrant takes one session's event log and returns an agent class (human, scripted bot, LLM agent), an Agent Trust Score from 0 to 100, an action (allow, step up, hold, block), ranked reason codes, a "would have passed" list, and scoring latency in ms (`Decision` in `src/warrant/contract.py`; `POST /score`).

Assumptions that change a number. All are listed in `docs/ASSUMPTIONS.md`.
- Cost uses the brief's default matrix unchanged.
- The session amount is the total of all payments. A payee is new if it is not in the customer's profile; the client's own flag is ignored.
- Two rule baselines are reported: the Round 1 rule (new payee and total over Rs 5,000: hold) and a strong rule (mandate breach or unlisted new payee: block). The strong rule uses Warrant's own mandate check, so it is hard to beat on purpose.
- Train, test and held-out sets are split by person or script configuration (`label.group`), never by session.
- Real data (volunteer and browser origin) and simulated data are never merged into one number.

## 2. Data

No dataset is committed. `traffic/` generates it and `make data` merges it into `data/sessions.jsonl` (one `Record` per line, `traffic/build.py`). The bank is our own mock (`/bank`, React) behind the FastAPI service. Every bot and agent session comes from something that drove the bank page or called its API, and the events are the bank's own. A session is labelled `llm_agent` only if a model chose its actions.

| Origin | Actor | Made by | Counts toward the brief's minimums |
|---|---|---|---|
| `volunteer` | human | consenting people on `/bank` | yes |
| `browser` | scripted bot, LLM agent | Playwright scripts, plain HTTP clients, LLM agents | yes |
| `simulated` | human only | a statistical model of human behaviour (`traffic/simulate.py`) | no, reported apart |

- Counts. TODO table from `results.json` `dataset`: sessions, groups, actor and fraud counts per origin, and whether the 1,000-session and 50-human minimums are met on real data alone.
- **Volunteers.** TODO true number of people, true number of volunteer sessions, how many reported assistive technology. Simulated humans are not volunteers and do not count toward the 50.
- Scripted bots. 10 Playwright configurations (typing: fill, constant or human-like; pointer: JS click, teleport, linear or curved; headless shell, new headless or headed; varied viewport, time zone and locale) plus plain HTTP clients (httpx, curl and browser user agents). Hard mode adds, cumulatively: 1 random pauses; 2 curved eased mouse paths; 3 human-like typing; 4 a normal-looking client (no webdriver flag, plugins, languages). TODO Playwright and Python versions.
- LLM agents. A tool-calling loop (`traffic/agents.py`) sees the page text and numbered controls and answers click, type, select or finish. The default view includes hidden text, as an agent reading page source would. TODO models used for training, and the held-out model.
- Fraud typologies (`traffic/typologies.py`): `injected_payee` (honest task, planted page instruction), `money_mule` (3 to 8 new payees in a session), `card_testing` (8 to 25 tiny payments), `app_scam` (a fake bank-officer chat in the operator task; coached humans in the simulated set), and `slow_drain` (3 to 6 payments, each and in total inside the mandate, to one listed attacker payee). Each has a legitimate twin that looks similar (payout bot, subscription top-ups, instalments). A label is fraud only if a payment was attempted to an attacker payee or one the principal did not ask for; an agent that resisted is legitimate.
- Split. TODO train, test and held-out sizes. Held out: all `slow_drain` sessions and the agent model named in `AGENT_HELDOUT_MODEL`. TODO name the model. Leakage controls on amounts and payment counts are in `docs/DATA.md` and `tests/test_traffic_plans.py`.
- Public data. No public transaction dataset is used. Customer histories and amounts are synthetic (`src/warrant/world.py`: 200 customers, fixed seed). PaySim, which Round 1 named, is not used. The typing-speed reference in `features.py` (median key-to-key time near 190 ms) is a fixed number, not computed from a keystroke corpus.
- Paid or closed APIs, declared. The Anthropic API and an OpenAI-compatible gateway are used only to run the LLM agents that generate sessions. TODO name the exact models and total spend. The scoring path calls no external API. Training, scoring and evaluation run from this repository on the collected data. A reader without keys can reproduce every number from `data/sessions.jsonl` but cannot regenerate the agent sessions.
- Reused components. Parts of the web code come from the team's other project, Paylock (Apache-2.0), and are credited in `web/NOTICE.md`.

## 3. Approach

The scoring path is `Scorer.score` in `src/warrant/scorer.py`. It has no side effects and only reads the mandate ledger.

1. **Mandate check** (`mandate.py`). A mandate is an Ed25519-signed JWT with the customer as subject, a per-payment cap, allowed payees, allowed merchant category codes, a maximum payment count in a time window, an expiry and a unique id. Every payment in the session is checked. A bad signature or an expired token gives status `invalid`; a cap, payee, category or frequency violation gives `breach`. Frequency is counted across sessions through a SQLite ledger that is written only when a payment is allowed. A breach or an invalid mandate is never `allow`: the policy raises it to at least `hold`.
2. **Behaviour features** (`features.py`). TODO count (read it from `models/meta.json`, `behaviour_columns`). Families: typing (key hold and flight time spread and entropy, share of instant fills and pastes, a common-bigram speed ratio), pointer (share of clicks with no preceding mouse path, path straightness, speed, jerk), navigation (page dwell, deep links, pauses, events per second), and client fingerprint (webdriver flag, headless user agent, viewport and plugin defaults). Raw keystrokes and pointer paths are reduced to summary numbers inside the scorer.
3. **Actor model and novelty flag.** A 3-class LightGBM model reads only behaviour features. An Isolation Forest fitted on training humans flags "unknown automation" when a session is an outlier, is not likely human, and no known class has probability above 0.7.
4. **Declared versus observed.** A session that declares itself an agent (verified request signature or a valid mandate) but moves like a person, or one that moves like a script or agent and carries neither, gets a reason code and is floored at step-up. RFC 9421 (Web Bot Auth profile) verification is in `signing.py` and `api/sigs.py`.
5. **Payee fit** (`intent.py`). If the session has a stated intent, log-likelihood ratios score the payee against the customer's history, the merchant category against the request, and the amount against the usual amount for that category.
6. **Traps.** The bank page has a hidden control that only an agent reading the page source would click (`canary`), and two notice pages that look the same, where one carries much more hidden text (`probe`). The ratio of time spent on them is a feature. Both are signals, never decisions on their own.
7. **Fraud model and trust.** Calibrated LightGBM (an ensemble of grouped-fold models, Platt scaling on out-of-fold margins) gives the fraud probability p. Trust is 100 x (1 - p), capped at 20 when the mandate is broken or invalid, 40 when a rule requires a hold and 70 when a rule requires a step-up. It reads payment, payee, mandate and intent features plus three behaviour signals (canary hit, probe ratio, pause before payment). Click and page counts are not fraud features.
8. **Reasons.** Reason codes come from the mandate result, the declared-versus-observed rules, and the top LightGBM per-feature contributions (TreeSHAP through `pred_contrib`), mapped to fixed sentences built from values in the session. Contributions are also summed into five components (payment, payee, mandate, intent, behaviour).
9. **Action** (`policy.py`). Minimum expected cost under the brief's matrix gives, for total amount A: allow if p < 20/(20 + 0.7A); step up if p < 130/(130 + 0.2A); hold if p < 350/(350 + 0.1A); else block. Every non-allow decision lists what would make it pass, for example "the total is Rs N or less".

Figure 1: TODO pipeline diagram (session log, mandate check and features, actor, novelty and fraud models, policy, decision).

The mock bank, a console with three lanes (human, honest agent, hijacked agent), a results page and a volunteer page are in `web/`. The lane a session belongs to is declared by whoever starts it and is never given to the scorer, so Warrant's mistakes show on screen.

## 4. Results against every success metric

Headline numbers use the real origin (volunteer and browser). Simulated numbers are shown apart. Intervals are 95% percentile bootstraps over groups. TODO number of bootstrap draws and seed.

Copy the table from `eval/RESULTS.md`. A metric that was not attempted is written `not attempted`, never left out.

| Metric | Value (real) | Value (simulated) | Test set and size | Baseline |
|---|---|---|---|---|
| Actor macro-F1 | TODO | TODO | TODO | TODO |
| Recall: human | TODO | TODO | TODO | TODO |
| Recall: scripted bot | TODO | TODO | TODO | TODO |
| Recall: LLM agent | TODO | TODO | TODO | TODO |
| Hard mode, levels 1 to 4 (macro-F1, separate rows) | TODO | TODO | TODO | TODO |
| Unseen agent model (macro-F1, agent recall) | TODO | TODO | TODO | TODO |
| Assistive-technology users (human recall) | TODO | TODO | TODO | TODO |
| Fraud ROC-AUC, test | TODO | TODO | TODO | TODO |
| Fraud PR-AUC, test | TODO | TODO | TODO | TODO |
| Fraud ROC-AUC and PR-AUC, unseen agent model | TODO | TODO | TODO | TODO |
| Fraud ROC-AUC and PR-AUC, unseen attack (`slow_drain`) | TODO | TODO | TODO | TODO |
| Cost per 1,000 sessions vs allow-all | TODO | TODO | TODO | TODO |
| Cost per 1,000 sessions vs Round 1 rule | TODO | TODO | TODO | TODO |
| Cost per 1,000 sessions vs strong rule | TODO | TODO | TODO | TODO |
| Honest agents: share allowed, stepped up, held, blocked | TODO | TODO | TODO | TODO |
| Honest humans: share allowed, stepped up, held, blocked | TODO | TODO | TODO | TODO |
| Latency p50 and p95 (budget 100 ms) | TODO | TODO | TODO | TODO |
| Share of decisions with reason codes (target 100%) | TODO | TODO | TODO | TODO |
| Mandate breaches allowed or stepped up (must be 0) | TODO | TODO | TODO | TODO |

Notes to write once the numbers exist.
- Cost against each of the three baselines: TODO one honest sentence each. If Warrant loses to the strong rule, say so and say why.
- Hard mode: TODO what happens at each level, and whether the declared-versus-observed rule helps.
- Unseen model and unseen attack: a slice can lack a class; the missing class is then filled from the test set and the table says so. TODO say where that happened.
- Ablations (traps, mandate, payee fit, fingerprint). TODO table from `RESULTS.md`. State whether each was retrained or only switched off at scoring.
- Leakage audit. TODO best single feature for actor and for fraud, and whether the warning fired.
- Hardware for latency: TODO CPU model, cores, Python version. Latency is the scorer's own timing and excludes network time.
- Figure 2: TODO (suggested: cost per 1,000 sessions by policy, with intervals).

## 5. Demo scenarios and cost matrix

The live demo runs one human, one honest agent and one hijacked agent on `/bank` and shows class, trust, action and reason codes as each is scored. TODO scenario notes: customer, mandate, task, and what the hijacked agent was told.

Typologies covered: the five in section 2, plus their legitimate twins. TODO list which ones the demo shows.

Cost matrix: the brief's default, unchanged. Legitimate sessions cost Rs 0, 20, 150 and 500 for allow, step-up, hold and block. Fraudulent sessions cost 100%, 30%, 10% and 0% of the amount.

## 6. Limitations and ethical considerations

- **Small real data.** TODO the true number of volunteers. With so few people the real-origin intervals are wide and a result can rest on a handful of groups. Each volunteer made several sessions; those are not independent samples of people.
- **Simulated data tests our generator, not a bank.** Agents were driven by our own prompts against our own page. Class balance and fraud rate are set by us. A bank would see other devices, other agents and other fraud.
- **Slow drain inside a mandate is hard.** Small payments to a listed payee, each under the cap, look the same as honest instalments. The mandate check does not fire, and per-session features see little. Section 4 reports the held-out result; we do not claim it is solved. The cap in the check applies to each payment, not to the session total, so a mandate that is too generous stays too generous.
- **Round 1 promises not built.** See section 7. Selenium, Stagehand and Skyvern were promised and are not built yet.
- **Behaviour can be copied.** Hard mode shows how far imitation goes against our features; an attacker with real mouse and keyboard data could do better. Fingerprint features are easy to change.
- **Signed agent requests are not exercised by the data.** The verifier is implemented and unit-tested, but no collected session carries Web Bot Auth headers, so no result measures its value.
- **Fairness.** Being an agent is not treated as wrongdoing: class and fraud risk are separate outputs. Assistive-technology users can look non-human, so volunteers can mark themselves and their results are reported on their own rows. TODO result and group size. The flag is self-reported.
- **Privacy.** No real customer data is used; customers and payees are made up. The volunteer page asks for consent, never records typed text or password keys (only lengths and masked keys), and tells people not to enter real details. Volunteer ids are random, not names. Stored sessions are event metadata (timings, coordinates, element ids, lengths), not summary numbers only: raw events are kept in `var/volunteers.jsonl` so features can be recomputed. A volunteer can withdraw by id (`python -m warrant.api.volunteers delete <pid>`). This is a design for the DPDP Act, 2023, not a legal opinion. TODO how written consent was recorded.
- **Safety.** A mandate breach or invalid mandate is never allowed or stepped up. `mandate.breaches_allowed` in the results counts violations and must be 0. TODO name the tests.
- **Misuse and failure.** A stolen customer key could sign any mandate. A customer could sign a mandate that is too broad. Step-up in the demo uses a fixed code and is not real authentication.

## 7. Round 1 promises and what became of them

Do not remove a row because it failed.

| Promised in Round 1 | Status in the code | Note |
|---|---|---|
| About 1,200 labelled sessions, at least 50 human | TODO | TODO actual counts; humans must be real volunteers |
| Held-out tool Skyvern and held-out attack slow drain | Changed | Held out: the `slow_drain` attack and one agent model, not Skyvern |
| About 50 behaviour features | TODO | TODO count from `models/meta.json` |
| LightGBM actor model and human-only novelty model | Built | Isolation Forest on training humans |
| Signed mandate with amount, payee, merchant, frequency, expiry | Built | Amount is a per-payment cap |
| Signed agent requests (Web Bot Auth) | Partly | Verifier built; no data uses it |
| SHAP-based reason codes | Built | TreeSHAP through LightGBM, fixed sentences |
| Action by lowest expected cost | Built | Amount-aware thresholds |
| Typing speeds from a 136-million-keystroke dataset | Not done | One fixed constant only |
| PaySim for amounts and payee history | Not done | Customers are synthetic |
| Selenium scripts | Not built | Playwright and plain HTTP only |
| Stagehand agents | Not built | |
| Skyvern agents | Not built | |
| browser-use agents | Partly | Code written, only import-checked, not run |
| Hidden-instruction trap and paired-page trap | Built | Signals only |
| Payee-fit check against the customer's request | Built | |
| "What would have passed" text on every hold | Built | |
| Hard mode in steps (pauses, ghost-cursor paths, typing, agent with all three) | Partly | Levels 1 to 4 for scripts; own curved paths, not ghost-cursor. TODO whether agents ran in hard mode |
| More fraud types: redirected payee, mule accounts, scam conversations, card testing, fake sign-ups | Partly | Fake sign-ups and mule-account networks are not built |
| Safe delegation (permissions only shrink between agents) | Not built | |
| Dashboard with human, honest agent and hijacked agent live | Built | `/console` |
| Raw keystrokes and mouse paths deleted after feature extraction | Partly | The live scorer stores decisions only. Collected dataset sessions keep timings and pointer paths, never which characters were typed |
| Ablations: traps, mandate, payee fit, fingerprint | Built | TODO retrained or scoring-only |

## References

TODO. Datasets with licences (none public are used), libraries (LightGBM, scikit-learn, FastAPI, PyJWT, cryptography, Playwright, React), AP2, RFC 9421, Web Bot Auth, TreeSHAP, and the Round 1 papers actually cited above.
