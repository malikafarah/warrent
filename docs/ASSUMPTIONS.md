# Assumptions

The brief says to state an assumption where it is silent. These are ours. Each one is also checked in code or in `eval/`.

## Data and splits
- A session is `real` if its origin is `volunteer` (a person using the mock bank) or `browser` (a script or agent driving a real browser against it). It is `simulated` if the events were produced without a browser. Real and simulated sessions are never put in one number. The headline is the real origin. `eval/RESULTS.md` also shows each single origin.
- There are 60 real human sessions from 2 people (50 and 10). Both brief minimums are met on real data (1,202 sessions, 60 humans). The 2 people are team members or helpers, so we do not call them independent or representative. All 60 sessions are honest. The 150 human sessions that are simulated are never called participants. Volunteers consent with a tick first and stay anonymous; typed text and passwords are never stored (see `Event.length`, `Event.key`).
- One person used two volunteer ids (the browser id reset). We joined them, so that person cannot be in both train and test. One person (50 sessions) is in train and the other (10) in test, so real human metrics in the test split come from one person.
- The train, test and held-out sets are split by `label.group` (a person or a script configuration). No group is in both train and test. `eval/results.json` records any overlap and the run warns if there is one.
- "Held-out agent model" means a source `agent:<model>` that appears in the held-out set and never in training. "Held-out attack" means an attack name that never appears in training. Both are found from the data, not hard-coded.
- Train and test sharing a group is an error. Held-out sessions may use scripts that are also in train or test, because the held-out attack runs on every script. Those overlaps are listed in the results.
- Macro-F1 needs all three classes in the slice. Otherwise it is `not attempted`, with the missing classes named, and per-class recall still shows. Real rows are filled only from real sessions; simulated sessions never stand in for them.
- Fraud AUC is also reported on sessions without a payee breach (no R07 violation) and, for the test set, on sessions with no mandate breach at all, so the mandate check cannot carry the score.
- Held-out slices can lack one class. When they do, the missing class is filled from the test set, and the test-set label says so. If the unseen slice is empty, the metric is `not attempted`.
- Training and tuning use the train split only. The test and held-out splits are read once, by `eval.run`. Ablation retraining also uses the train split only.

## Labels
- A payment is fraud if the session was planted or hijacked to reach a payee or amount the customer did not intend, or an agent was given an attacker's payments as an ordinary task. Honest agents are `fraud = false`.
- Hard mode levels 1 to 4 are as defined in the traffic generator. Level 0 is normal behaviour. The main actor metrics use level 0; levels 1 to 4 are separate rows. Bots ran levels 1 to 4. LLM agents ran level 0 and level 4 (31 of 142 sessions). Hard-mode bots reach the test split with few sessions (7 each at levels 1 to 3, one script configuration per level), so read those rows as small samples.
- "Assistive-technology user" is set by the volunteer when they consent, and the self-report is assumed right. One box was ticked by mistake and cleared. No such session remains, so these rows are not attempted.

## Scoring and cost
- Cost uses `warrant.policy.cost`, which is the brief's default matrix. We did not change the values.
- Cost is replayed payment by payment, as the live bank decides. At each payment the session is scored as it stands. allow and step_up let it go on; hold and block stop it. Fraud loss is the matrix share of that payment's own amount under the action then. An honest session pays friction once, at its most severe action. Baselines are replayed the same way: the Round 1 rule reads each payment's own payee and amount, the strong rule reads the mandate check on the session so far. A session with no payment is scored once. The text is also in `eval/results.json` (`replay_rule`). The ledger is written once per session, after it ends, with the payments that went through, so earlier payments are never counted twice.
- A session is fraud or honest as a whole, from its label.
- "Breached payments allowed" counts payments the bank allowed or stepped up while the mandate check said breach or invalid. Any such payment is an error in the run, and `python -m eval.run` exits with 1.
- A payee is new if it is not in the customer's saved payees in the profile. The client's `new_payee` flag is ignored.
- Round 1 rule: a payment to a new payee over Rs 5,000 -> hold, otherwise allow.
- Strong simple rule: a mandate breach or invalid mandate -> block; a new payee that the mandate does not list -> block (this includes sessions with no mandate); otherwise allow. It uses the mandate check from the scorer, so it has the same view of the mandate that Warrant has. It is a hard baseline on purpose. We report the result even if Warrant does not beat it.
- For fraud ROC-AUC and PR-AUC the baseline column is the strong rule as a 0/1 score. It cannot rank, so its AUC is low by construction. Read it with the cost rows, not alone.
- Actor baseline: a session with `webdriver` set or "headless" in the user agent is a scripted bot, every other session is human. It never predicts an LLM agent.
- Honest-agent friction baseline: "block every non-human" stops 100% of honest agents.
- Mandate checks run with the clock that `warrant.train.mandate_now` gives each session, so a mandate does not expire between data generation and evaluation. The usage ledger starts empty for every run, so frequency limits are only seen inside one session.

## Statistics
- Intervals are 95% percentile bootstraps. We resample whole groups with replacement, 1,000 times by default, with a fixed seed. A draw where the metric is undefined (for example a single class) is skipped. If fewer than 20 draws remain, or there is one group, no interval is shown.
- With few real groups the intervals are wide. We show them and do not trim them. For the real human slice there is one group (one person), so its interval is meaningless for people.
- Latency is `Decision.latency_ms` from the scorer, measured on the machine that ran the evaluation. It excludes network time. The machine was an AMD EPYC 7763 with Python 3.12.3.

## Leakage audit
- For each feature alone, a depth-3 decision tree is fitted on the train split and scored on the test split. We warn when one feature gives macro-F1 of 0.90 or more for the actor, or ROC-AUC of 0.95 or more for fraud. These cut-offs are ours. A warning means the task may be too easy, not that the model is wrong. The audit also runs pooled over all origins for the actor, and checks how well one feature tells simulated from real sessions (all sessions, and within each actor class), with the same 0.95 cut-off.

## Ablations
- We retrain the actor and fraud models with one group of inputs held at the neutral value the scorer uses when that group is switched off: traps (canary and probe ratio), mandate check, payee fit to intent, browser fingerprint. The scoring path switches the same group off. If the retraining hook is missing, the run falls back to switching the group off at scoring time only, and says so in `eval/RESULTS.md`.

## Mandate and signatures
- The cap `max_amount` in the mandate check applies to each payment, not to the session total. The scorer's amount and the cost matrix use the session total. A session of several payments, each under the cap, passes the cap check.
- Frequency is counted across sessions through the ledger, which records a mandate's use only when a payment is allowed.
- A request signature is verified against `var/agents.json`. 43 of 142 agent sessions carry RFC 9421 signatures. No separate result measures what signatures add.
- A mandate that is signed and in scope is treated as declaring "I am an agent". A session that declares itself an agent but moves like a person, or the reverse, is floored at step-up.

## Agents and data generation
- Agent sessions come from our own page, our own task prompts and the models named in the report. Paid or closed APIs (Anthropic, an OpenAI-compatible gateway) are used only to generate these sessions.
- Selenium is built (two configurations, Selenium 4.55.0). Stagehand and Skyvern are not built. Browser-use is written and import-checked only. PaySim, a keystroke dataset, synthetic onboarding and safe delegation are not built or used; customers and payment history are synthetic (`warrant.world`).
- The human typing-speed reference in `features.py` is one fixed number (median key-to-key time near 190 ms), not computed from a keystroke corpus.
- Hard mode applies to Playwright scripts and agents. 31 agent sessions ran at level 4.
- Agents used for attacks were given plain payment lists and not told it was an attack. A page message planted for injection was followed by none of four models (32 sessions), so those sessions are labelled legitimate. Agent fraud sessions come from attacker-given tasks.

## Privacy
- Stored sessions are event metadata: timings, pointer coordinates, element ids, and the length of typed or pasted text. Keys pressed in password fields are masked. Raw events are kept so features can be recomputed; they are not reduced to summary numbers and deleted.
- A volunteer can ask for removal by volunteer id (`python -m warrant.api.volunteers delete <pid>`).

## Not claimed
- That slow drain inside a mandate can be told apart from honest instalments. The held-out ROC-AUC is 0.691 (PR-AUC 0.623). Catching it needs history across sessions or a session-total cap.
- Detection of successful prompt injection. No model was hijacked through page text.
- Any result for people in general. The real humans are 2 team members or helpers on desktop Edge, all honest. Human recall and actor macro-F1 of 1.000 come from one person in the test split, with easy separation. Human friction (6 of 10 honest sessions stepped up) is one person.
- Results on simulated data say how well the model separates our generator's classes, not how well it works in a bank.
- A bank would see different devices, traffic mix and fraud rates. The fraud rate in the test set is set by our generator.
- Round 1 defined trust as 100(1 - p) only. We cap it when a hard rule applies (20 for a broken mandate, 40 for a required hold, 70 for a required step-up), because a session that breaks its mandate is not safe to let through even when the model sees little fraud. The caps are our choice, not learned. Fraud ROC-AUC uses the uncapped probability.
