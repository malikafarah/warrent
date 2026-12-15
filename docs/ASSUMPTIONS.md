# Assumptions

The brief says to state an assumption where it is silent. These are ours. Each one is also checked in code or in `eval/`.

## Data and splits
- A session is `real` if its origin is `volunteer` (a person using the mock bank) or `browser` (a script or agent driving a real browser against it). It is `simulated` if the events were produced without a browser. Real and simulated sessions are never put in one number. The headline is the real origin. `eval/RESULTS.md` also shows each single origin.
- Volunteers gave written consent and are anonymous. Only engineered features and event metadata are kept; typed text and passwords are never stored (see `Event.length`, `Event.key`).
- The train, test and held-out sets are split by `label.group` (a person or a script configuration). No group is in more than one set. `eval/results.json` records any overlap and the run warns if there is one.
- "Held-out agent model" means a source `agent:<model>` that appears in the held-out set and never in training. "Held-out attack" means an attack name that never appears in training. Both are found from the data, not hard-coded.
- Held-out slices can lack one class. When they do, the missing class is filled from the test set, and the test-set label says so. If the unseen slice is empty, the metric is `not attempted`.
- Training and tuning use the train split only. The test and held-out splits are read once, by `eval.run`. Ablation retraining also uses the train split only.

## Labels
- A payment is fraud if the session was planted or hijacked to reach a payee or amount the customer did not intend. Honest agents are `fraud = false`.
- Hard mode levels 1 to 4 are as defined in the traffic generator. Level 0 is normal behaviour. The main actor metrics use level 0; levels 1 to 4 are separate rows.
- "Assistive-technology user" is set by the volunteer when they consent. We assume the self-report is right.

## Scoring and cost
- Cost uses `warrant.policy.cost`, which is the brief's default matrix. We did not change the values.
- The amount of a session is the total of all its payments.
- A payee is new if it is not in the customer's saved payees in the profile. The client's `new_payee` flag is ignored.
- Round 1 rule: new payee and total over Rs 5,000 -> hold, otherwise allow.
- Strong simple rule: a mandate breach or invalid mandate -> block; a new payee that the mandate does not list -> block (this includes sessions with no mandate); otherwise allow. It uses the mandate check from the scorer, so it has the same view of the mandate that Warrant has. It is a hard baseline on purpose. We report the result even if Warrant does not beat it.
- For fraud ROC-AUC and PR-AUC the baseline column is the strong rule as a 0/1 score. It cannot rank, so its AUC is low by construction. Read it with the cost rows, not alone.
- Actor baseline: a session with `webdriver` set or "headless" in the user agent is a scripted bot, every other session is human. It never predicts an LLM agent.
- Honest-agent friction baseline: "block every non-human" stops 100% of honest agents.
- Mandate checks run with the clock that `warrant.train.mandate_now` gives each session, so a mandate does not expire between data generation and evaluation. The usage ledger starts empty for every run, so frequency limits are only seen inside one session.

## Statistics
- Intervals are 95% percentile bootstraps. We resample whole groups with replacement, 1,000 times by default, with a fixed seed. A draw where the metric is undefined (for example a single class) is skipped. If fewer than 20 draws remain, or there is one group, no interval is shown.
- With few volunteers the real-origin intervals are wide. We show them and do not trim them.
- Latency is `Decision.latency_ms` from the scorer, measured on the machine that ran the evaluation. It excludes network time. The report must name the CPU.

## Leakage audit
- For each feature alone, a depth-3 decision tree is fitted on the train split and scored on the test split. We warn when one feature gives macro-F1 of 0.90 or more for the actor, or ROC-AUC of 0.95 or more for fraud. These cut-offs are ours. A warning means the task may be too easy, not that the model is wrong.

## Ablations
- We retrain the actor and fraud models with one group of inputs held at the neutral value the scorer uses when that group is switched off: traps (canary and probe ratio), mandate check, payee fit to intent, browser fingerprint. The scoring path switches the same group off. If the retraining hook is missing, the run falls back to switching the group off at scoring time only, and says so in `eval/RESULTS.md`.

## Mandate and signatures
- The cap `max_amount` in the mandate check applies to each payment, not to the session total. The scorer's amount and the cost matrix use the session total. A session of several payments, each under the cap, passes the cap check.
- Frequency is counted across sessions through the ledger, which records a mandate's use only when a payment is allowed.
- A request signature is verified against `var/agents.json`. No collected session carries Web Bot Auth headers, so the signature path is tested by unit tests only and no reported number depends on it.
- A mandate that is signed and in scope is treated as declaring "I am an agent". A session that declares itself an agent but moves like a person, or the reverse, is floored at step-up.

## Agents and data generation
- Agent sessions come from our own page, our own task prompts and the models named in the report. Paid or closed APIs (Anthropic, an OpenAI-compatible gateway) are used only to generate these sessions.
- Selenium, Stagehand and Skyvern are not built. Browser-use is written but was not run. PaySim is not used; customers and payment history are synthetic (`warrant.world`).
- The human typing-speed reference in `features.py` is one fixed number (median key-to-key time near 190 ms), not computed from a keystroke corpus.
- Hard mode applies to scripts. TODO whether any agent sessions were collected in hard mode.

## Privacy
- Stored sessions are event metadata: timings, pointer coordinates, element ids, and the length of typed or pasted text. Keys pressed in password fields are masked. Raw events are kept so features can be recomputed; they are not reduced to summary numbers and deleted.
- A volunteer can ask for removal by volunteer id (`python -m warrant.api.volunteers delete <pid>`).

## Not claimed
- That slow drain inside a mandate can be told apart from honest instalments. We report the held-out result and expect it to be weak.
- Results on simulated data say how well the model separates our generator's classes, not how well it works in a bank.
- A bank would see different devices, traffic mix and fraud rates. The fraud rate in the test set is set by our generator.
