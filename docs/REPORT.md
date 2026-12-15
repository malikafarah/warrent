# Warrant: Know Your Agent. Technical report

Team: TODO team name and members. Problem 2, Know Your Agent. Perfios x IIT Bombay Techfest 2026, Round 2.
Repository: TODO URL. Commit: TODO hash. Reproduce every number with `make setup data train eval`.

Length budget: 6 pages at 10.5 pt, two figures at most. Page budget is next to each heading. Delete these notes at the end. Every `TODO` below must be gone before submission. Every number comes from `eval/results.json`, never from memory.

## 1. Problem framing and assumptions (0.75 page)

- What the bank needs to know: who is acting (human, scripted bot, LLM agent), and whether the payment is allowed. TODO two to three sentences.
- Our four outputs per session: class, trust score 0 to 100, action, ranked reason codes, latency. TODO confirm against the final API.
- Assumptions that change a number: see `docs/ASSUMPTIONS.md`. TODO list the three that matter most (cost matrix, strong baseline, group splits).

## 2. Data (1 page)

- Origins and counts. TODO table from `results.json` `dataset`: sessions, groups, and classes, per origin (volunteer, browser, simulated).
- **Volunteers: TODO true number of volunteers, true number of volunteer sessions, how many used assistive technology.** Consent and privacy steps: TODO.
- Browser traffic: TODO tools used (Playwright, Selenium, HTTP) and agent frameworks, with versions.
- Agent models: TODO models used for training, and the one held out.
- Fraud typologies covered and how each was made: TODO one line each (redirected payee, slow drain within the mandate, others actually built).
- Hard mode levels 1 to 4: TODO what each level does.
- Split: TODO train, test, held-out sizes. Held-out agent model: TODO. Held-out attack: TODO. Groups never cross sets.
- Public data used and licences: TODO (for example PaySim for amounts). Remove if unused.
- Declared paid or closed APIs, and what each was used for: TODO. The core solution runs from the repository without them.

## 3. Approach (1.25 pages)

- Behaviour features: TODO count and families (typing, pointer, navigation, client fingerprint).
- Actor model and novelty model: TODO.
- Mandate: signed token, checks on amount, payee, merchant, frequency, expiry. A breach or invalid mandate is never allowed. TODO format.
- Payee-fit check: TODO.
- Traps (hidden instruction, paired page): TODO.
- Fraud model and trust score: TODO.
- Action by expected cost, and the "would have passed" text: TODO.
- Figure 1: TODO pipeline diagram.

## 4. Results against every success metric (1.75 pages)

Headline numbers are the real origin (volunteer and browser). Simulated numbers are shown apart. Intervals are 95% bootstrap by group.

Results summary table. One row per success metric. Copy from `eval/RESULTS.md`. A metric we did not do is written `not attempted`, never left out.

| Metric | Value (real) | Value (simulated) | Test set and size | Baseline |
|---|---|---|---|---|
| Actor macro-F1 | TODO | TODO | TODO | TODO |
| Recall: human | TODO | TODO | TODO | TODO |
| Recall: scripted bot | TODO | TODO | TODO | TODO |
| Recall: LLM agent | TODO | TODO | TODO | TODO |
| Hard mode, level 1 to 4 (macro-F1, separate) | TODO | TODO | TODO | TODO |
| Unseen agent model (macro-F1, recall) | TODO | TODO | TODO | TODO |
| Assistive-technology users (human recall) | TODO | TODO | TODO | TODO |
| Fraud ROC-AUC, test | TODO | TODO | TODO | TODO |
| Fraud PR-AUC, test | TODO | TODO | TODO | TODO |
| Fraud ROC-AUC and PR-AUC, unseen agent model | TODO | TODO | TODO | TODO |
| Fraud ROC-AUC and PR-AUC, unseen attack | TODO | TODO | TODO | TODO |
| Cost per 1,000 sessions vs allow-all | TODO | TODO | TODO | TODO |
| Cost per 1,000 sessions vs Round 1 rule | TODO | TODO | TODO | TODO |
| Cost per 1,000 sessions vs strong rule | TODO | TODO | TODO | TODO |
| Honest agents: allow, step-up, hold, block | TODO | TODO | TODO | TODO |
| Honest humans: allow, step-up, hold, block | TODO | TODO | TODO | TODO |
| Latency p50 and p95 (budget 100 ms) | TODO | TODO | TODO | TODO |
| Share of decisions with reason codes (target 100%) | TODO | TODO | TODO | TODO |
| Mandate breaches allowed (must be 0) | TODO | TODO | TODO | TODO |

- Cost against all three baselines. TODO one honest sentence on each. If Warrant loses to the strong rule, say so here and say why.
- Ablations (traps, mandate, payee fit, fingerprint). TODO table from `RESULTS.md` and what each part adds or does not add. State whether each ablation was retrained or switched off at scoring only.
- Leakage audit. TODO best single feature for actor and for fraud, and whether the warning fired.
- Hardware for latency: TODO CPU, cores, Python version.
- Figure 2: TODO (suggested: cost per 1,000 by policy, with intervals).

## 5. Demo scenarios and cost matrix (0.5 page)

- Human, legitimate agent and malicious agent run live, with class, trust, action and reasons shown. TODO scenario notes.
- Typologies covered: TODO.
- Cost matrix used: TODO the brief's default, or the justified change.

## 6. Limitations and ethical considerations (0.75 page)

- Real data is small. TODO number of volunteers and what that does to the intervals. Say plainly that the real-origin intervals are wide.
- Simulated data tests our generator, not a bank. TODO.
- Anything the leakage audit or ablations showed. TODO.
- Metrics we could not measure or that fall short. TODO.
- Fairness: assistive-technology users are reported on their own. TODO result and what we did about it. Being an agent is not treated as wrongdoing: class and fraud risk are separate outputs.
- Privacy: no raw text, no passwords, summary features only. Consent and deletion. DPDP Act, 2023. TODO exact steps taken.
- Safety: a mandate breach is never allowed. TODO how the tests prove it.
- Misuse and failure modes (evasion, key theft, a customer signing a bad mandate). TODO.

## 7. Round 1 promises not attempted (0.5 page)

List what the Round 1 proposal said and what became of it. Do not remove a row because it failed.

| Promised in Round 1 | Status | Note |
|---|---|---|
| About 1,200 labelled sessions, at least 50 human | TODO | TODO actual counts |
| Held-out tool Skyvern and held-out attack slow drain | TODO | TODO what was actually held out |
| Behaviour features, about 50 | TODO | TODO actual count |
| LightGBM actor model and human-only novelty model | TODO | |
| Signed mandate with amount, payee, merchant, frequency, expiry checks | TODO | |
| Signed agent requests (Web Bot Auth) | TODO | |
| SHAP-based reason codes | TODO | |
| Action by lowest expected cost | TODO | |
| Typing speeds from a public keystroke dataset | TODO | |
| PaySim for amounts and payee history | TODO | |
| Hidden-instruction trap and paired-page trap | TODO | |
| Payee-fit check against the customer's request | TODO | |
| "What would have passed" text on every hold | TODO | |
| Hard mode in steps (pauses, ghost-cursor paths, typing, agent with all three) | TODO | |
| More fraud types: redirected payee, mule accounts, scam conversations, card testing, fake sign-ups | TODO | list each |
| Safe delegation (permissions only shrink between agents) | TODO | |
| Dashboard with human, honest agent and hijacked agent live | TODO | |
| Ablations: traps, mandate, payee fit, fingerprint | TODO | |

## References

TODO datasets with licences, libraries, papers cited in sections above.
