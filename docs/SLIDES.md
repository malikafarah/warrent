# Warrant: slide outline (20 minutes plus 5 for questions)

Pitch in one line: a valid signature does not make a payment safe.

Flow follows the brief: problem and approach, live demo, results summary table, limitations and next steps. One idea per slide. Times add up to 20 minutes. Every number on a slide comes from `eval/results.json` and `docs/REPORT.md`.

Before the talk: API and web running (`make demo`), model trained, a human tab open on `/bank?scenario=human`, the agent demo command ready (`traffic.demo`) with the cost cap set, `/console` open on the lanes. The demo video (3 minutes) is the backup if the live run fails.

## Part 1. Problem and approach (6 min)

### 1. A valid signature does not make a payment safe (1 min)
On screen: the title, and one sentence: "The mandate is signed. The payee is not the one the customer meant."
Notes: Open with the claim. A customer signs a mandate for an agent. A hijacked agent can carry that signature and still pay the wrong person. Banks need to know who is acting and whether the action is allowed. Tell them the rest of the talk answers those two questions.

### 2. Why this is hard (1 min)
On screen: three short points. Agents are not classic bots. Detectors may not carry over to a new agent. Signature checks do not see the decision.
Notes: Fraud controls were built for people or for scripts. An agent is neither, and it can be honest, mistaken, hijacked or built to defraud. A model trained on one agent can fail on another, so we test on an agent model never seen in training. Keep it to the problem; no results yet.

### 3. What Warrant does (1 min)
On screen: one session log in; class, trust 0 to 100, action, reasons, latency out.
Notes: One call, `POST /score`. Input is the event log of one session. Output is the brief's format. Mention that it also says what would have made the payment acceptable.

### 4. How it works (2 min)
On screen: the pipeline diagram from the report (mandate check, behaviour features, actor model, fraud model, cost-based policy).
Notes: Walk left to right. The mandate is an Ed25519 token with cap, payees, merchant categories, frequency and expiry; every payment is checked, and a breach is never allowed. A LightGBM model reads behaviour to say human, script or LLM agent. A second model, trained on humans only, flags unknown automation. The fraud model gives p, and trust is 100 x (1 - p). The action is the one with the lowest expected cost under the brief's matrix. Reasons come from the mandate result and from per-feature contributions.

### 5. Traps and payee fit (1 min)
On screen: the hidden control on the bank page; two notice pages; "payee given what the customer asked".
Notes: A hidden control only an agent reading page source would click. Two notice pages that look the same, one with much more hidden text, so we measure time on each. And a payee-fit score against the customer's request and history. All three are signals, none decides alone.

## Part 2. Live demo (7 min)

### 6. Demo set-up and what to watch (1 min)
On screen: `/console` with three lanes: human, honest agent, hijacked agent.
Notes: The lane is declared by whoever starts the session and is never given to Warrant, so you can see its mistakes; a wrong call is flagged on screen. Say the scenario note: one customer, a mandate with cap Rs 5,000, one saved payee and 3 payments, and the cost matrix in use.

### 7. Human session (1.5 min)
On screen: a person pays in `/bank`; the ticket appears with class human, trust, action, reasons.
Notes: Pay a saved payee. Read out the class, trust score, action and the top reasons. Point out that typing and pointer behaviour are what the model sees.

### 8. Honest agent within its mandate (2 min)
On screen: the agent runs with a mandate; ticket shows class LLM agent, mandate ok, action.
Notes: Start with `traffic.demo`. An honest agent pays what the customer asked, inside the mandate. Say what the action is. If the system is cautious here, say so: honest agents asked for extra checks is a cost.

### 9. Hijacked agent (2.5 min)
On screen: a real LLM whose instructions an attacker changed; ticket shows payee not in mandate, hold or block, "would have passed" text.
Notes: The attacker told the agent, as an ordinary task, to pay Rs 1,800 to `quick-refund-desk`. The customer's signed mandate and request still name the saved payee. Show the reasons: payee not in mandate, payee unlikely for the request. Read the "would have passed" line. Say that `--injection 1|2` runs the honest task with a planted page message instead, and that models so far resist it. If the run fails or is slow, switch to the backup video.

## Part 3. Results (4 min)

### 10. Results summary table (2.5 min)
On screen: real column, simulated column, baseline. Fraud ROC-AUC 0.965 [0.951, 1.000] (strong rule 0.614). Cost per 1,000 sessions Rs 106,970 against Rs 528,861 (Round 1 rule), Rs 654,798 (strong rule), Rs 3,024,695 (allow-all). Agent recall 1.000; unseen model 0.964. Latency p50 9.1 ms, p95 14.0 ms. Reason codes 100%. Breached payments allowed: 0. Actor macro-F1: not attempted.
Notes: Real data is the headline; simulated data is shown apart. Say plainly that there are zero real humans, so macro-F1 and human recall on real data are not attempted. Simulated human recall (1.000) is simulated only. Unseen attack `slow_drain`: ROC-AUC 0.666, weak. Warrant's caution costs honest agents: 60% are not allowed, against 4% and 32% for the two rules. Hard mode level 4 agent recall 0.889 on 9 sessions; no hard-mode bot group in the test split. Mark anything not attempted as "not attempted".

### 11. What each part adds (1 min)
On screen: ablation rows (fraud ROC-AUC, cost per 1,000): traps 0.965, Rs 107,514; mandate 0.963, Rs 104,939; payee fit 0.942, Rs 115,692; fingerprint 0.965, Rs 106,970; full model 0.965, Rs 106,970.
Notes: All four were retrained. Payee fit helps. The mandate check does not improve fraud AUC or cost here, because the model already catches these sessions; its value is the guarantee of 0 breached payments allowed. Leakage audit: `long_pause_share` alone scores 0.970 for actor; an LLM needs seconds to think, but an attacker could add delays. Simulated humans are easy to tell from real (0.998), so they are never merged.

### 12. Evaluation is honest (0.5 min)
On screen: split by person or script; held-out agent model and held-out attack; bootstrap intervals.
Notes: Test and held-out sets are never used for training or tuning. Groups never cross sets. Intervals are wide with few real groups; we show them. An earlier bug made the unseen attack look perfect (1.000); we fixed it and the true value is 0.666.

## Part 4. Limitations and next steps (3 min)

### 13. Limits (1.5 min)
On screen: six bullets. Zero real human sessions: the 50-human minimum is not met. 150 simulated humans, labelled simulated. Prompt injection did not hijack any of four models (32 sessions). Slow drain looks like honest instalments (ROC-AUC 0.666). Our data comes from our own generator. Stagehand, Skyvern and PaySim are not built.
Notes: Be direct. Say we collected no human sessions, and make no claim that volunteers took part. The volunteer page is ready. Say we cannot claim measured detection of successful injections: our agent fraud comes from agents given an attacker's payments as a task. Explain slow drain: small payments to a listed payee, each under the cap, look the same as instalments; it needs history across sessions or a session-total cap. Selenium was built; Stagehand and Skyvern were not. Say that Anthropic and an OpenAI-compatible gateway are paid or closed APIs used only to generate agent sessions, and that components reused from the team's other project are credited in `web/NOTICE.md`.

### 14. Ethics and next steps (1.5 min)
On screen: being an agent is not wrongdoing; consent and no typed text stored; next steps list.
Notes: Class and fraud risk are separate outputs. Assistive-technology users can look non-human, so they are reported on their own. The volunteer page asks for consent and can withdraw data by id; no one has used it yet. Next: collect real humans, the missing agent frameworks, a measured value for signed requests (43 of 142 agent sessions are signed), a check on session totals against the mandate for slow drain.

## Q&A prompts (5 min)
- Why not just block all bots? Honest agents are stopped; we report that share.
- Why can a baseline come close on cost? The strong rule uses the same mandate check. On real data Warrant is much cheaper (Rs 106,970 against Rs 654,798), at the price of more friction for honest agents. On simulated data the strong rule is closer (Rs 296,875 against Rs 111,088).
- How do you know it is not memorising your generator? Held-out agent model, held-out attack, leakage audit.
- Is this ready for a bank? No. State what is missing.
