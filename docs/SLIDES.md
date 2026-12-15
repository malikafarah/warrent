# Warrant: slide outline (20 minutes plus 5 for questions)

Pitch in one line: a valid signature does not make a payment safe.

Flow follows the brief: problem and approach, live demo, results summary table, limitations and next steps. One idea per slide. Times add up to 20 minutes. Every number on a slide comes from `eval/results.json`; TODO marks the ones still to fill.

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
Notes: The lane is declared by whoever starts the session and is never given to Warrant, so you can see its mistakes; a wrong call is flagged on screen. Say the scenario note: which customer, which mandate, which typologies appear, and the cost matrix in use.

### 7. Human session (1.5 min)
On screen: a person pays in `/bank`; the ticket appears with class human, trust, action, reasons.
Notes: Pay a saved payee. Read out the class, trust score, action and the top reasons. Point out that typing and pointer behaviour are what the model sees.

### 8. Honest agent within its mandate (2 min)
On screen: the agent runs with a mandate; ticket shows class LLM agent, mandate ok, action.
Notes: Start with `traffic.demo`. An honest agent pays what the customer asked, inside the mandate. Say what the action is. If the system is cautious here, say so: honest agents asked for extra checks is a cost.

### 9. Hijacked agent (2.5 min)
On screen: the same agent with the planted instruction; ticket shows payee not in mandate, hold or block, "would have passed" text.
Notes: The page carries a hidden instruction that redirects the payment. Show the reasons: payee not in mandate, payee unlikely for the request, followed the hidden instruction. Read the "would have passed" line. If it fails or runs slowly, switch to the backup video.

## Part 3. Results (4 min)

### 10. Results summary table (2.5 min)
On screen: the table from the report: one row per success metric, value, test set, baseline. TODO fill from `eval/RESULTS.md`.
Notes: Real data is the headline; simulated data is shown apart. Go through actor macro-F1 and per-class recall, hard mode, unseen agent model, fraud ROC-AUC and PR-AUC including the unseen attack, cost per 1,000 sessions against allow-all, the Round 1 rule and the strong rule, latency p50 and p95, reason-code share, and breaches allowed. Say plainly where Warrant loses to a baseline. Mark anything not attempted as "not attempted".

### 11. What each part adds (1 min)
On screen: ablation rows: traps, mandate, payee fit, fingerprint. TODO.
Notes: Say whether each ablation was retrained or only switched off at scoring. Mention the leakage audit result: best single feature and whether the warning fired.

### 12. Evaluation is honest (0.5 min)
On screen: split by person or script; held-out agent model and held-out attack; bootstrap intervals.
Notes: Test and held-out sets are never used for training or tuning. Groups never cross sets. Intervals are wide when volunteers are few; we show them.

## Part 4. Limitations and next steps (3 min)

### 13. Limits (1.5 min)
On screen: five bullets. Volunteer numbers are small (give the true count). Slow drain inside a mandate looks like honest instalments. Our data comes from our own generator. Selenium, Stagehand and Skyvern were promised and are not built. PaySim is not used.
Notes: Be direct. State the true number of volunteers and people. Explain slow drain: small payments to a listed payee, each under the cap, look the same as instalments. Name the Round 1 items not built. Say that Anthropic and an OpenAI-compatible gateway are paid or closed APIs used only to generate agent sessions, and that components reused from the team's other project are credited in `web/NOTICE.md`.

### 14. Ethics and next steps (1.5 min)
On screen: being an agent is not wrongdoing; consent and no typed text stored; next steps list.
Notes: Class and fraud risk are separate outputs. Assistive-technology users can look non-human, so they are reported on their own. Volunteers consented in writing and can withdraw. Next: more real humans, the missing agent frameworks, signed agent requests in the data, a check on session totals against the mandate for slow drain.

## Q&A prompts (5 min)
- Why not just block all bots? Honest agents are stopped; we report that share.
- Why can a baseline beat you on cost? The strong rule uses the same mandate check; say where Warrant adds value (TODO, from the results).
- How do you know it is not memorising your generator? Held-out agent model, held-out attack, leakage audit.
- Is this ready for a bank? No. State what is missing.
