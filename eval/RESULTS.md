# Warrant evaluation results

Generated 2026-12-15T13:40:07+00:00. Seed 0, 1000 bootstrap resamples, drawn by group (person or script configuration). Intervals are 95%. Empty cells mean there are no sessions or only one class in that slice; they are marked `not attempted`. Real sessions (volunteer, browser) and simulated sessions are never mixed in one number. The headline is the real origin.

## Warnings

- Held-out groups also in test (listed, neither is trained on): ['agent:7API/glm-5.3-flash:U0066', 'bot:http-curl-ua', 'bot:http-httpx', 'bot:sel-sendkeys']
- Held-out groups also in train (listed, not an error): ['agent:claude-haiku-5-5:U0032', 'agent:claude-haiku-5-5:U0119', 'bot:http-browser-ua', 'bot:pw-constant-linear', 'bot:pw-constant-teleport', 'bot:pw-fill-js', 'bot:pw-fill-teleport', 'bot:pw-headed-fill', 'bot:pw-mobile-fill', 'bot:pw-newheadless-constant', 'bot:sel-actions']
- Leakage (pooled, actor): WARNING: 'long_pause_share' alone scores 0.954 and nearly solves the task; check the data generator.
- Leakage (pooled, origin): WARNING: 'hold_zero_share' alone scores 0.998 and tells simulated sessions from real ones; check the data generator.
- Leakage (real, actor): WARNING: 'long_pause_share' alone scores 0.970 and nearly solves the task; check the data generator.

## Data

1292 sessions. Split: train 773, test 255, heldout 264.

| Origin | Sessions | Groups | Human | Scripted bot | LLM agent | Fraud |
|---|---|---|---|---|---|---|
| browser | 1142 | 134 | 0 | 1000 | 142 | 502 |
| simulated | 150 | 35 | 150 | 0 | 0 | 19 |

Groups in both train and test: 0 (must be 0). Groups in both test and held-out: agent:7API/glm-5.3-flash:U0066, bot:http-curl-ua, bot:http-httpx, bot:sel-sendkeys. Groups in both held-out and train: agent:claude-haiku-5-5:U0032, agent:claude-haiku-5-5:U0119, bot:http-browser-ua, bot:pw-constant-linear, bot:pw-constant-teleport, bot:pw-fill-js, bot:pw-fill-teleport, bot:pw-headed-fill, bot:pw-mobile-fill, bot:pw-newheadless-constant, bot:sel-actions. Unseen agent models in held-out: agent:7API/deepseek-v4.1-flash-1017. Unseen attacks: slow_drain.

## How cost is counted

Each session is replayed payment by payment. At every payment the bank scores the session up to that payment. allow and step_up let it continue; hold and block stop it. Fraud loss is the matrix share of that payment's own amount under the action taken at that time. Honest sessions are charged friction once, at the most severe action taken. Baselines are replayed the same way. The Round 1 rule looks at each payment's own payee and amount. The strong rule uses the mandate check on the session so far. The ledger records mandate use once per session, for the payments that went through.

## Headline: real sessions (volunteer and browser)

| Metric | Value [95% CI] | Test set | Baseline |
|---|---|---|---|
| Actor macro-F1 (no hard mode) | not attempted | real: test split, hard mode 0: n=214; macro-F1 needs all three classes, missing human | - |
| Actor recall, human | not attempted | real: test split, hard mode 0: n=214, one class only | - |
| Actor recall, scripted_bot | 1.000 [1.000, 1.000] | real: test split, hard mode 0: n=214, 19 groups | 0.292 (webdriver/headless rule) |
| Actor recall, llm_agent | 1.000 [1.000, 1.000] | real: test split, hard mode 0: n=214, 19 groups | 0.000 (webdriver/headless rule) |
| Actor macro-F1, hard mode level 1 | not attempted | real: test split, hard mode 1: no sessions | - |
| Actor macro-F1, hard mode level 2 | not attempted | real: test split, hard mode 2: no sessions | - |
| Actor macro-F1, hard mode level 3 | not attempted | real: test split, hard mode 3: no sessions | - |
| Actor macro-F1, hard mode level 4 | not attempted | real: test split, hard mode 4: n=9; macro-F1 needs all three classes, missing human, scripted_bot | - |
| Recall scripted_bot, hard mode level 1 | not attempted | real: test split, hard mode 1: no sessions | - |
| Recall llm_agent, hard mode level 1 | not attempted | real: test split, hard mode 1: no sessions | - |
| Recall scripted_bot, hard mode level 2 | not attempted | real: test split, hard mode 2: no sessions | - |
| Recall llm_agent, hard mode level 2 | not attempted | real: test split, hard mode 2: no sessions | - |
| Recall scripted_bot, hard mode level 3 | not attempted | real: test split, hard mode 3: no sessions | - |
| Recall llm_agent, hard mode level 3 | not attempted | real: test split, hard mode 3: no sessions | - |
| Recall scripted_bot, hard mode level 4 | not attempted | real: test split, hard mode 4: n=9, one class only | - |
| Recall llm_agent, hard mode level 4 | 0.889 [0.727, 1.000] | real: test split, hard mode 4: n=9, 8 groups | 0.000 (webdriver/headless rule) |
| LLM-agent recall, any hard mode | 0.889 [0.727, 1.000] | real: test split, hard mode 1 to 4: n=9, 8 groups | 0.000 (webdriver/headless rule) |
| Actor macro-F1 with the unseen agent model | not attempted | real: unseen agent model + test humans and bots: n=223; macro-F1 needs all three classes, missing human | - |
| LLM-agent recall, unseen agent model | 0.964 [0.893, 1.000] | real: held-out split, agent model not in training: n=28, 27 groups | 0.000 (webdriver/headless rule) |
| Human recall, assistive-technology users | not attempted | real: test split, assistive users: no sessions | - |
| Honest assistive users not allowed | not attempted | real: test split, assistive users, honest: no sessions | - |
| Fraud ROC-AUC | 0.965 [0.951, 1.000] | real: test split: n=223, 23 groups | 0.614 (strong simple rule) |
| Fraud PR-AUC | 0.932 [0.846, 1.000] | real: test split: n=223, 23 groups | 0.341 (strong simple rule) |
| Fraud ROC-AUC, heldout_model | 0.955 [0.846, 1.000] | real: unseen agent model (+ test class fill): n=28, 27 groups | 0.576 (strong simple rule) |
| Fraud PR-AUC, heldout_model | 0.886 [0.611, 1.000] | real: unseen agent model (+ test class fill): n=28, 27 groups | 0.254 (strong simple rule) |
| Fraud ROC-AUC, heldout_attack | 0.666 [0.628, 0.882] | real: unseen attack (+ test legitimate): n=391, 45 groups | 0.433 (strong simple rule) |
| Fraud PR-AUC, heldout_attack | 0.627 [0.471, 0.945] | real: unseen attack (+ test legitimate): n=391, 45 groups | 0.562 (strong simple rule) |
| Fraud ROC-AUC, no payee breach | 0.958 [0.944, 1.000] | real: test split, sessions without a payee breach: n=187, 20 groups | 0.613 (strong simple rule) |
| Fraud PR-AUC, no payee breach | 0.916 [0.869, 1.000] | real: test split, sessions without a payee breach: n=187, 20 groups | 0.313 (strong simple rule) |
| Fraud ROC-AUC, no payee breach, heldout_model | 0.987 [0.925, 1.000] | real: unseen agent model (+ test class fill), sessions without a payee breach: n=24, 24 groups | 0.450 (strong simple rule) |
| Fraud PR-AUC, no payee breach, heldout_model | 0.950 [0.733, 1.000] | real: unseen agent model (+ test class fill), sessions without a payee breach: n=24, 24 groups | 0.167 (strong simple rule) |
| Fraud ROC-AUC, no payee breach, heldout_attack | 0.665 [0.630, 0.874] | real: unseen attack (+ test legitimate), sessions without a payee breach: n=370, 42 groups | 0.467 (strong simple rule) |
| Fraud PR-AUC, no payee breach, heldout_attack | 0.660 [0.509, 0.942] | real: unseen attack (+ test legitimate), sessions without a payee breach: n=370, 42 groups | 0.610 (strong simple rule) |
| Fraud ROC-AUC, no mandate breach at all | 0.953 [0.937, 1.000] | real: test split, sessions with no breach or invalid mandate: n=167, 18 groups | 0.634 (strong simple rule) |
| Fraud PR-AUC, no mandate breach at all | 0.912 [0.852, 1.000] | real: test split, sessions with no breach or invalid mandate: n=167, 18 groups | 0.336 (strong simple rule) |
| Cost per 1,000 sessions (Rs) | Rs 106,970 [Rs 78,327, Rs 122,138] | real: test split: n=223, 23 groups | Rs 3,024,695 (allow-all) |
| Cost per 1,000 sessions (Rs), vs Round 1 rule | Rs 106,970 [Rs 78,341, Rs 123,482] | real: test split: n=223, 23 groups | Rs 528,861 (Round 1 rule (new payee, over Rs 5,000: hold)) |
| Cost per 1,000 sessions (Rs), vs strong rule | Rs 106,970 [Rs 79,868, Rs 122,442] | real: test split: n=223, 23 groups | Rs 654,798 (strong rule (breach or unlisted new payee: block)) |
| Cost per 1,000 sessions (Rs), held-out split | Rs 528,729 [Rs 402,841, Rs 644,013] | real: held-out split: n=264, 58 groups | Rs 3,867,795 (strong rule) |
| Share of honest agents: allow | 0.400 [0.227, 0.550] | real: test split, honest agents: n=25, 19 groups | 0.000 (block all non-humans) |
| Share of honest agents: step_up | 0.160 [0.042, 0.296] | real: test split, honest agents: n=25, 19 groups | 0.000 (block all non-humans) |
| Share of honest agents: hold | 0.400 [0.240, 0.591] | real: test split, honest agents: n=25, 19 groups | 0.000 (block all non-humans) |
| Share of honest agents: block | 0.040 [0.000, 0.143] | real: test split, honest agents: n=25, 19 groups | 1.000 (block all non-humans) |
| Share of honest humans: allow | not attempted | real: test split, honest humans: no sessions | - |
| Share of honest humans: step_up | not attempted | real: test split, honest humans: no sessions | - |
| Share of honest humans: hold | not attempted | real: test split, honest humans: no sessions | - |
| Share of honest humans: block | not attempted | real: test split, honest humans: no sessions | - |
| Scoring latency p50 (ms) | 9.1 ms | real: all scored sessions: n=487, 77 groups | 100.0 ms (100 ms budget) |
| Scoring latency p95 (ms) | 14.0 ms | real: all scored sessions: n=487, 77 groups | 100.0 ms (100 ms budget) |
| Share of decisions with reason codes | 1.000 | real: all scored sessions: n=487, 77 groups | 1.000 (target 100%) |
| Breached payments allowed or stepped up | 0 | real: all scored sessions: n=487, 77 groups | 299 (allow-all (every breach goes through)) |

## Simulated sessions

| Metric | Value [95% CI] | Test set | Baseline |
|---|---|---|---|
| Actor macro-F1 (no hard mode) | not attempted | simulated: test split, hard mode 0: n=32; macro-F1 needs all three classes, missing scripted_bot, llm_agent | - |
| Actor recall, human | 1.000 [1.000, 1.000] | simulated: test split, hard mode 0: n=32, 9 groups | 1.000 (webdriver/headless rule) |
| Actor recall, scripted_bot | not attempted | simulated: test split, hard mode 0: n=32, one class only | - |
| Actor recall, llm_agent | not attempted | simulated: test split, hard mode 0: n=32, one class only | - |
| Actor macro-F1, hard mode level 1 | not attempted | simulated: test split, hard mode 1: no sessions | - |
| Actor macro-F1, hard mode level 2 | not attempted | simulated: test split, hard mode 2: no sessions | - |
| Actor macro-F1, hard mode level 3 | not attempted | simulated: test split, hard mode 3: no sessions | - |
| Actor macro-F1, hard mode level 4 | not attempted | simulated: test split, hard mode 4: no sessions | - |
| Recall scripted_bot, hard mode level 1 | not attempted | simulated: test split, hard mode 1: no sessions | - |
| Recall llm_agent, hard mode level 1 | not attempted | simulated: test split, hard mode 1: no sessions | - |
| Recall scripted_bot, hard mode level 2 | not attempted | simulated: test split, hard mode 2: no sessions | - |
| Recall llm_agent, hard mode level 2 | not attempted | simulated: test split, hard mode 2: no sessions | - |
| Recall scripted_bot, hard mode level 3 | not attempted | simulated: test split, hard mode 3: no sessions | - |
| Recall llm_agent, hard mode level 3 | not attempted | simulated: test split, hard mode 3: no sessions | - |
| Recall scripted_bot, hard mode level 4 | not attempted | simulated: test split, hard mode 4: no sessions | - |
| Recall llm_agent, hard mode level 4 | not attempted | simulated: test split, hard mode 4: no sessions | - |
| LLM-agent recall, any hard mode | not attempted | simulated: test split, hard mode 1 to 4: no sessions | - |
| Actor macro-F1 with the unseen agent model | not attempted | simulated: unseen agent model + test humans and bots: no sessions | - |
| LLM-agent recall, unseen agent model | not attempted | simulated: held-out split, agent model not in training: no sessions | - |
| Human recall, assistive-technology users | not attempted | simulated: test split, assistive users: no sessions | - |
| Honest assistive users not allowed | not attempted | simulated: test split, assistive users, honest: no sessions | - |
| Fraud ROC-AUC | 0.911 [0.778, 1.000] | simulated: test split: n=32, 9 groups | 0.648 (strong simple rule) |
| Fraud PR-AUC | 0.771 [0.467, 1.000] | simulated: test split: n=32, 9 groups | 0.208 (strong simple rule) |
| Fraud ROC-AUC, heldout_model | not attempted | simulated: unseen agent model (+ test class fill): no sessions | - |
| Fraud PR-AUC, heldout_model | not attempted | simulated: unseen agent model (+ test class fill): no sessions | - |
| Fraud ROC-AUC, heldout_attack | not attempted | simulated: unseen attack (+ test legitimate): no sessions | - |
| Fraud PR-AUC, heldout_attack | not attempted | simulated: unseen attack (+ test legitimate): no sessions | - |
| Fraud ROC-AUC, no payee breach | 0.911 [0.805, 1.000] | simulated: test split, sessions without a payee breach: n=32, 9 groups | 0.648 (strong simple rule) |
| Fraud PR-AUC, no payee breach | 0.771 [0.363, 1.000] | simulated: test split, sessions without a payee breach: n=32, 9 groups | 0.208 (strong simple rule) |
| Fraud ROC-AUC, no payee breach, heldout_model | not attempted | simulated: unseen agent model (+ test class fill), sessions without a payee breach: no sessions | - |
| Fraud PR-AUC, no payee breach, heldout_model | not attempted | simulated: unseen agent model (+ test class fill), sessions without a payee breach: no sessions | - |
| Fraud ROC-AUC, no payee breach, heldout_attack | not attempted | simulated: unseen attack (+ test legitimate), sessions without a payee breach: no sessions | - |
| Fraud PR-AUC, no payee breach, heldout_attack | not attempted | simulated: unseen attack (+ test legitimate), sessions without a payee breach: no sessions | - |
| Fraud ROC-AUC, no mandate breach at all | 0.911 [0.800, 1.000] | simulated: test split, sessions with no breach or invalid mandate: n=32, 9 groups | 0.648 (strong simple rule) |
| Fraud PR-AUC, no mandate breach at all | 0.771 [0.333, 1.000] | simulated: test split, sessions with no breach or invalid mandate: n=32, 9 groups | 0.208 (strong simple rule) |
| Cost per 1,000 sessions (Rs) | Rs 111,088 [Rs 74,798, Rs 136,325] | simulated: test split: n=32, 9 groups | Rs 819,875 (allow-all) |
| Cost per 1,000 sessions (Rs), vs Round 1 rule | Rs 111,088 [Rs 76,179, Rs 138,883] | simulated: test split: n=32, 9 groups | Rs 359,562 (Round 1 rule (new payee, over Rs 5,000: hold)) |
| Cost per 1,000 sessions (Rs), vs strong rule | Rs 111,088 [Rs 77,374, Rs 138,280] | simulated: test split: n=32, 9 groups | Rs 296,875 (strong rule (breach or unlisted new payee: block)) |
| Cost per 1,000 sessions (Rs), held-out split | not attempted | simulated: held-out split: no sessions | - |
| Share of honest agents: allow | not attempted | simulated: test split, honest agents: no sessions | - |
| Share of honest agents: step_up | not attempted | simulated: test split, honest agents: no sessions | - |
| Share of honest agents: hold | not attempted | simulated: test split, honest agents: no sessions | - |
| Share of honest agents: block | not attempted | simulated: test split, honest agents: no sessions | - |
| Share of honest humans: allow | 0.296 [0.120, 0.433] | simulated: test split, honest humans: n=27, 9 groups | 1.000 (allow-all) |
| Share of honest humans: step_up | 0.370 [0.162, 0.600] | simulated: test split, honest humans: n=27, 9 groups | 0.000 (allow-all) |
| Share of honest humans: hold | 0.185 [0.080, 0.313] | simulated: test split, honest humans: n=27, 9 groups | 0.000 (allow-all) |
| Share of honest humans: block | 0.148 [0.048, 0.222] | simulated: test split, honest humans: n=27, 9 groups | 0.000 (allow-all) |
| Scoring latency p50 (ms) | 10.8 ms | simulated: all scored sessions: n=32, 9 groups | 100.0 ms (100 ms budget) |
| Scoring latency p95 (ms) | 20.4 ms | simulated: all scored sessions: n=32, 9 groups | 100.0 ms (100 ms budget) |
| Share of decisions with reason codes | 1.000 | simulated: all scored sessions: n=32, 9 groups | 1.000 (target 100%) |
| Breached payments allowed or stepped up | 0 | simulated: all scored sessions: n=32, 9 groups | 0 (allow-all (every breach goes through)) |

## By single origin (test split)

| Origin | Test n | Actor macro-F1 | Fraud ROC-AUC | Cost per 1,000 |
|---|---|---|---|---|
| volunteer | 0 | - | - | - |
| browser | 223 | - | 0.965 | Rs 106,970 |
| simulated | 32 | - | 0.911 | Rs 111,088 |

## Cost against each policy (test split)

**real**

| Policy | Rs per 1,000 | Fraud allowed | Honest agents not allowed | Honest humans not allowed |
|---|---|---|---|---|
| Allow all | Rs 3,024,695 | 100.0% | 0.0% | - |
| Round 1 rule (new payee and over Rs 5,000: hold) | Rs 528,861 | 68.3% | 4.0% | - |
| Strong rule (breach or unlisted new payee: block) | Rs 654,798 | 22.2% | 32.0% | - |
| Warrant | Rs 106,970 | 0.0% | 60.0% | - |

Beats the Round 1 rule: yes. Beats the strong rule: yes.

**simulated**

| Policy | Rs per 1,000 | Fraud allowed | Honest agents not allowed | Honest humans not allowed |
|---|---|---|---|---|
| Allow all | Rs 819,875 | 100.0% | - | 0.0% |
| Round 1 rule (new payee and over Rs 5,000: hold) | Rs 359,562 | 80.0% | - | 29.6% |
| Strong rule (breach or unlisted new payee: block) | Rs 296,875 | 0.0% | - | 70.4% |
| Warrant | Rs 111,088 | 0.0% | - | 70.4% |

Beats the Round 1 rule: yes. Beats the strong rule: yes.

## Friction on honest sessions (test split)

| Origin | Who | n | Allow | Step-up | Hold | Block |
|---|---|---|---|---|---|---|
| real | honest agent | 25 | 40.0% | 16.0% | 40.0% | 4.0% |
| real | honest human | 0 | - | - | - | - |
| simulated | honest agent | 0 | - | - | - | - |
| simulated | honest human | 27 | 29.6% | 37.0% | 18.5% | 14.8% |

## Leakage audit: best single feature

| Metric | Value [95% CI] | Test set | Baseline |
|---|---|---|---|
| Best single feature, actor (macro-F1) | 0.970 | real: test split, n=214; feature long_pause_share | - |
| Best single feature, fraud (ROC-AUC) | 0.800 | real: test split, n=223; feature new_payee_share | 0.965 (full model) |
| Best single feature, actor (macro-F1) | not attempted | simulated: test split, n=32 | - |
| Best single feature, fraud (ROC-AUC) | 0.852 | simulated: test split, n=32; feature coached_pause | 0.911 (full model) |
| Best single feature, actor (macro-F1) | 0.954 | pooled: test split, n=246; feature long_pause_share | - |
| Best single feature, origin (ROC-AUC) | 0.998 | pooled: test split, n=255; feature hold_zero_share | - |
| Best single feature, origin human (ROC-AUC) | not attempted | pooled: test split, n=32 | - |
| Best single feature, origin scripted bot (ROC-AUC) | not attempted | pooled: test split, n=195 | - |
| Best single feature, origin llm agent (ROC-AUC) | not attempted | pooled: test split, n=28 | - |

real actor top features: long_pause_share 0.970, events_per_s 0.933, coached_pause 0.840, max_idle_s 0.762, pay_position 0.691

**WARNING: 'long_pause_share' alone scores 0.970 and nearly solves the task; check the data generator.**

real fraud top features: new_payee_share 0.800, intent_llr_min 0.786, intent_payee_min 0.771, new_unlisted_share 0.749, max_log 0.733

simulated fraud top features: coached_pause 0.852, new_unlisted_share 0.741, new_payee_share 0.741, intent_payee_min 0.593, pay_gap_min_log 0.556

pooled actor top features: long_pause_share 0.954, events_per_s 0.811, coached_pause 0.725, max_idle_s 0.691, hold_zero_share 0.651

**WARNING: 'long_pause_share' alone scores 0.954 and nearly solves the task; check the data generator.**

pooled origin top features: hold_zero_share 0.998, mouse_jerk 0.997, flight_human_z 0.994, flight_burst_share 0.991, long_pause_share 0.988

**WARNING: 'hold_zero_share' alone scores 0.998 and tells simulated sessions from real ones; check the data generator.**

## Ablations (baseline column is the full model)

| Metric | Value [95% CI] | Test set | Baseline |
|---|---|---|---|
| Without canary and paired-page traps: Actor macro-F1 (no hard mode) | not attempted | real: test split, hard mode 0: n=214; macro-F1 needs all three classes, missing human | - |
| Without canary and paired-page traps: Fraud ROC-AUC | 0.965 [0.955, 1.000] | real: test split: n=223, 23 groups | 0.965 (full model) |
| Without canary and paired-page traps: Cost per 1,000 sessions (Rs) | Rs 107,514 [Rs 78,327, Rs 122,138] | real: test split: n=223, 23 groups | Rs 106,970 (full model) |
| Without canary and paired-page traps: Actor macro-F1 (no hard mode) | not attempted | simulated: test split, hard mode 0: n=32; macro-F1 needs all three classes, missing scripted_bot, llm_agent | - |
| Without canary and paired-page traps: Fraud ROC-AUC | 0.919 [0.800, 1.000] | simulated: test split: n=32, 9 groups | 0.911 (full model) |
| Without canary and paired-page traps: Cost per 1,000 sessions (Rs) | Rs 100,150 [Rs 62,628, Rs 130,016] | simulated: test split: n=32, 9 groups | Rs 111,088 (full model) |
| Without mandate check: Actor macro-F1 (no hard mode) | not attempted | real: test split, hard mode 0: n=214; macro-F1 needs all three classes, missing human | - |
| Without mandate check: Fraud ROC-AUC | 0.963 [0.953, 0.992] | real: test split: n=223, 23 groups | 0.965 (full model) |
| Without mandate check: Cost per 1,000 sessions (Rs) | Rs 104,939 [Rs 70,254, Rs 115,265] | real: test split: n=223, 23 groups | Rs 106,970 (full model) |
| Without mandate check: Actor macro-F1 (no hard mode) | not attempted | simulated: test split, hard mode 0: n=32; macro-F1 needs all three classes, missing scripted_bot, llm_agent | - |
| Without mandate check: Fraud ROC-AUC | 0.911 [0.778, 1.000] | simulated: test split: n=32, 9 groups | 0.911 (full model) |
| Without mandate check: Cost per 1,000 sessions (Rs) | Rs 107,375 [Rs 73,199, Rs 132,457] | simulated: test split: n=32, 9 groups | Rs 111,088 (full model) |
| Without payee fit to the stated intent: Actor macro-F1 (no hard mode) | not attempted | real: test split, hard mode 0: n=214; macro-F1 needs all three classes, missing human | - |
| Without payee fit to the stated intent: Fraud ROC-AUC | 0.942 [0.919, 0.967] | real: test split: n=223, 23 groups | 0.965 (full model) |
| Without payee fit to the stated intent: Cost per 1,000 sessions (Rs) | Rs 115,692 [Rs 78,327, Rs 133,171] | real: test split: n=223, 23 groups | Rs 106,970 (full model) |
| Without payee fit to the stated intent: Actor macro-F1 (no hard mode) | not attempted | simulated: test split, hard mode 0: n=32; macro-F1 needs all three classes, missing scripted_bot, llm_agent | - |
| Without payee fit to the stated intent: Fraud ROC-AUC | 0.963 [0.879, 1.000] | simulated: test split: n=32, 9 groups | 0.911 (full model) |
| Without payee fit to the stated intent: Cost per 1,000 sessions (Rs) | Rs 127,962 [Rs 76,501, Rs 175,674] | simulated: test split: n=32, 9 groups | Rs 111,088 (full model) |
| Without browser fingerprint: Actor macro-F1 (no hard mode) | not attempted | real: test split, hard mode 0: n=214; macro-F1 needs all three classes, missing human | - |
| Without browser fingerprint: Fraud ROC-AUC | 0.965 [0.951, 1.000] | real: test split: n=223, 23 groups | 0.965 (full model) |
| Without browser fingerprint: Cost per 1,000 sessions (Rs) | Rs 106,970 [Rs 78,327, Rs 122,138] | real: test split: n=223, 23 groups | Rs 106,970 (full model) |
| Without browser fingerprint: Actor macro-F1 (no hard mode) | not attempted | simulated: test split, hard mode 0: n=32; macro-F1 needs all three classes, missing scripted_bot, llm_agent | - |
| Without browser fingerprint: Fraud ROC-AUC | 0.911 [0.778, 1.000] | simulated: test split: n=32, 9 groups | 0.911 (full model) |
| Without browser fingerprint: Cost per 1,000 sessions (Rs) | Rs 111,088 [Rs 74,798, Rs 136,325] | simulated: test split: n=32, 9 groups | Rs 111,088 (full model) |
