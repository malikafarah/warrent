# Warrant evaluation results

Generated 2026-12-15T16:18:02+00:00. Seed 0, 1000 bootstrap resamples, drawn by group (person or script configuration). Intervals are 95%. Empty cells mean there are no sessions or only one class in that slice; they are marked `not attempted`. Real sessions (volunteer, browser) and simulated sessions are never mixed in one number. The headline is the real origin.

## Warnings

- Held-out groups also in test (listed, neither is trained on): ['agent:7API/glm-5.3-flash:U0066', 'bot:http-curl-ua', 'bot:http-httpx', 'bot:pw-fill-js']
- Held-out groups also in train (listed, not an error): ['agent:claude-haiku-5-5:U0032', 'agent:claude-haiku-5-5:U0119', 'bot:http-browser-ua', 'bot:pw-constant-linear', 'bot:pw-constant-teleport', 'bot:pw-fill-teleport', 'bot:pw-headed-fill', 'bot:pw-mobile-fill', 'bot:pw-newheadless-constant', 'bot:sel-actions', 'bot:sel-sendkeys']
- Leakage (pooled, origin): WARNING: 'mouse_speed' alone scores 0.996 and tells simulated sessions from real ones; check the data generator.
- Leakage (pooled, origin_human): WARNING: 'mouse_jerk' alone scores 1.000 and tells simulated sessions from real ones; check the data generator.

## Data

1352 sessions. Split: train 820, test 268, heldout 264.

| Origin | Sessions | Groups | Human | Scripted bot | LLM agent | Fraud |
|---|---|---|---|---|---|---|
| volunteer | 60 | 2 | 60 | 0 | 0 | 0 |
| browser | 1142 | 134 | 0 | 1000 | 142 | 502 |
| simulated | 150 | 35 | 150 | 0 | 0 | 19 |

Groups in both train and test: 0 (must be 0). Groups in both test and held-out: agent:7API/glm-5.3-flash:U0066, bot:http-curl-ua, bot:http-httpx, bot:pw-fill-js. Groups in both held-out and train: agent:claude-haiku-5-5:U0032, agent:claude-haiku-5-5:U0119, bot:http-browser-ua, bot:pw-constant-linear, bot:pw-constant-teleport, bot:pw-fill-teleport, bot:pw-headed-fill, bot:pw-mobile-fill, bot:pw-newheadless-constant, bot:sel-actions, bot:sel-sendkeys. Unseen agent models in held-out: agent:7API/deepseek-v4.1-flash-1017. Unseen attacks: slow_drain.

## How cost is counted

Each session is replayed payment by payment. At every payment the bank scores the session up to that payment. allow and step_up let it continue; hold and block stop it. Fraud loss is the matrix share of that payment's own amount under the action taken at that time. Honest sessions are charged friction once, at the most severe action taken. Baselines are replayed the same way. The Round 1 rule looks at each payment's own payee and amount. The strong rule uses the mandate check on the session so far. The ledger records mandate use once per session, for the payments that went through.

## Headline: real sessions (volunteer and browser)

| Metric | Value [95% CI] | Test set | Baseline |
|---|---|---|---|
| Actor macro-F1 (no hard mode) | 1.000 [1.000, 1.000] | real: test split, hard mode 0: n=199, 20 groups | 0.139 (webdriver/headless rule) |
| Actor recall, human | 1.000 [1.000, 1.000] | real: test split, hard mode 0: n=199, 20 groups | 1.000 (webdriver/headless rule) |
| Actor recall, scripted_bot | 1.000 [1.000, 1.000] | real: test split, hard mode 0: n=199, 20 groups | 0.188 (webdriver/headless rule) |
| Actor recall, llm_agent | 1.000 [1.000, 1.000] | real: test split, hard mode 0: n=199, 20 groups | 0.000 (webdriver/headless rule) |
| Actor macro-F1, hard mode level 1 | not attempted | real: test split, hard mode 1: n=7; macro-F1 needs all three classes, missing human, llm_agent | - |
| Actor macro-F1, hard mode level 2 | not attempted | real: test split, hard mode 2: n=7; macro-F1 needs all three classes, missing human, llm_agent | - |
| Actor macro-F1, hard mode level 3 | not attempted | real: test split, hard mode 3: n=7; macro-F1 needs all three classes, missing human, llm_agent | - |
| Actor macro-F1, hard mode level 4 | not attempted | real: test split, hard mode 4: n=20; macro-F1 needs all three classes, missing human | - |
| Recall scripted_bot, hard mode level 1 | 0.714 | real: test split, hard mode 1: n=7, 1 groups | 1.000 (webdriver/headless rule) |
| Recall llm_agent, hard mode level 1 | not attempted | real: test split, hard mode 1: n=7, one class only | - |
| Recall scripted_bot, hard mode level 2 | 1.000 | real: test split, hard mode 2: n=7, 1 groups | 1.000 (webdriver/headless rule) |
| Recall llm_agent, hard mode level 2 | not attempted | real: test split, hard mode 2: n=7, one class only | - |
| Recall scripted_bot, hard mode level 3 | 1.000 | real: test split, hard mode 3: n=7, 1 groups | 1.000 (webdriver/headless rule) |
| Recall llm_agent, hard mode level 3 | not attempted | real: test split, hard mode 3: n=7, one class only | - |
| Recall scripted_bot, hard mode level 4 | 1.000 [1.000, 1.000] | real: test split, hard mode 4: n=20, 9 groups | 0.000 (webdriver/headless rule) |
| Recall llm_agent, hard mode level 4 | 0.889 [0.727, 1.000] | real: test split, hard mode 4: n=20, 9 groups | 0.000 (webdriver/headless rule) |
| LLM-agent recall, any hard mode | 0.889 [0.727, 1.000] | real: test split, hard mode 1 to 4: n=41, 9 groups | 0.000 (webdriver/headless rule) |
| Actor macro-F1 with the unseen agent model | 0.971 [0.929, 1.000] | real: unseen agent model + test humans and bots: n=208, 31 groups | 0.136 (webdriver/headless rule) |
| LLM-agent recall, unseen agent model | 0.929 [0.821, 1.000] | real: held-out split, agent model not in training: n=28, 27 groups | 0.000 (webdriver/headless rule) |
| Human recall, assistive-technology users | not attempted | real: test split, assistive users: no sessions | - |
| Honest assistive users not allowed | not attempted | real: test split, assistive users, honest: no sessions | - |
| Fraud ROC-AUC | 0.963 [0.938, 1.000] | real: test split: n=240, 24 groups | 0.624 (strong simple rule) |
| Fraud PR-AUC | 0.923 [0.810, 1.000] | real: test split: n=240, 24 groups | 0.330 (strong simple rule) |
| Fraud ROC-AUC, heldout_model | 0.970 [0.869, 1.000] | real: unseen agent model (+ test class fill): n=28, 27 groups | 0.576 (strong simple rule) |
| Fraud PR-AUC, heldout_model | 0.933 [0.722, 1.000] | real: unseen agent model (+ test class fill): n=28, 27 groups | 0.254 (strong simple rule) |
| Fraud ROC-AUC, heldout_attack | 0.691 [0.651, 0.886] | real: unseen attack (+ test legitimate): n=407, 46 groups | 0.441 (strong simple rule) |
| Fraud PR-AUC, heldout_attack | 0.623 [0.475, 0.937] | real: unseen attack (+ test legitimate): n=407, 46 groups | 0.542 (strong simple rule) |
| Fraud ROC-AUC, no payee breach | 0.953 [0.929, 1.000] | real: test split, sessions without a payee breach: n=200, 21 groups | 0.629 (strong simple rule) |
| Fraud PR-AUC, no payee breach | 0.892 [0.745, 1.000] | real: test split, sessions without a payee breach: n=200, 21 groups | 0.310 (strong simple rule) |
| Fraud ROC-AUC, no payee breach, heldout_model | 1.000 [1.000, 1.000] | real: unseen agent model (+ test class fill), sessions without a payee breach: n=24, 24 groups | 0.450 (strong simple rule) |
| Fraud PR-AUC, no payee breach, heldout_model | 1.000 [1.000, 1.000] | real: unseen agent model (+ test class fill), sessions without a payee breach: n=24, 24 groups | 0.167 (strong simple rule) |
| Fraud ROC-AUC, no payee breach, heldout_attack | 0.694 [0.653, 0.894] | real: unseen attack (+ test legitimate), sessions without a payee breach: n=382, 43 groups | 0.479 (strong simple rule) |
| Fraud PR-AUC, no payee breach, heldout_attack | 0.657 [0.513, 0.937] | real: unseen attack (+ test legitimate), sessions without a payee breach: n=382, 43 groups | 0.595 (strong simple rule) |
| Fraud ROC-AUC, no mandate breach at all | 0.948 [0.918, 1.000] | real: test split, sessions with no breach or invalid mandate: n=182, 19 groups | 0.649 (strong simple rule) |
| Fraud PR-AUC, no mandate breach at all | 0.888 [0.745, 1.000] | real: test split, sessions with no breach or invalid mandate: n=182, 19 groups | 0.336 (strong simple rule) |
| Cost per 1,000 sessions (Rs) | Rs 108,951 [Rs 64,854, Rs 133,313] | real: test split: n=240, 24 groups | Rs 2,838,100 (allow-all) |
| Cost per 1,000 sessions (Rs), vs Round 1 rule | Rs 108,951 [Rs 49,272, Rs 133,859] | real: test split: n=240, 24 groups | Rs 495,183 (Round 1 rule (new payee, over Rs 5,000: hold)) |
| Cost per 1,000 sessions (Rs), vs strong rule | Rs 108,951 [Rs 59,505, Rs 132,274] | real: test split: n=240, 24 groups | Rs 890,962 (strong rule (breach or unlisted new payee: block)) |
| Cost per 1,000 sessions (Rs), held-out split | Rs 602,655 [Rs 466,849, Rs 733,085] | real: held-out split: n=264, 58 groups | Rs 3,867,795 (strong rule) |
| Share of honest agents: allow | 0.440 [0.261, 0.613] | real: test split, honest agents: n=25, 19 groups | 0.000 (block all non-humans) |
| Share of honest agents: step_up | 0.160 [0.040, 0.318] | real: test split, honest agents: n=25, 19 groups | 0.000 (block all non-humans) |
| Share of honest agents: hold | 0.360 [0.200, 0.542] | real: test split, honest agents: n=25, 19 groups | 0.000 (block all non-humans) |
| Share of honest agents: block | 0.040 [0.000, 0.143] | real: test split, honest agents: n=25, 19 groups | 1.000 (block all non-humans) |
| Share of honest humans: allow | 0.400 | real: test split, honest humans: n=10, 1 groups | 1.000 (allow-all) |
| Share of honest humans: step_up | 0.600 | real: test split, honest humans: n=10, 1 groups | 0.000 (allow-all) |
| Share of honest humans: hold | 0.000 | real: test split, honest humans: n=10, 1 groups | 0.000 (allow-all) |
| Share of honest humans: block | 0.000 | real: test split, honest humans: n=10, 1 groups | 0.000 (allow-all) |
| Scoring latency p50 (ms) | 7.7 ms | real: all scored sessions: n=504, 78 groups | 100.0 ms (100 ms budget) |
| Scoring latency p95 (ms) | 11.4 ms | real: all scored sessions: n=504, 78 groups | 100.0 ms (100 ms budget) |
| Share of decisions with reason codes | 1.000 | real: all scored sessions: n=504, 78 groups | 1.000 (target 100%) |
| Breached payments allowed or stepped up | 0 | real: all scored sessions: n=504, 78 groups | 321 (allow-all (every breach goes through)) |

## Simulated sessions

| Metric | Value [95% CI] | Test set | Baseline |
|---|---|---|---|
| Actor macro-F1 (no hard mode) | not attempted | simulated: test split, hard mode 0: n=28; macro-F1 needs all three classes, missing scripted_bot, llm_agent | - |
| Actor recall, human | 1.000 [1.000, 1.000] | simulated: test split, hard mode 0: n=28, 8 groups | 1.000 (webdriver/headless rule) |
| Actor recall, scripted_bot | not attempted | simulated: test split, hard mode 0: n=28, one class only | - |
| Actor recall, llm_agent | not attempted | simulated: test split, hard mode 0: n=28, one class only | - |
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
| Fraud ROC-AUC | 0.969 [0.848, 1.000] | simulated: test split: n=28, 8 groups | 0.625 (strong simple rule) |
| Fraud PR-AUC | 0.893 [0.582, 1.000] | simulated: test split: n=28, 8 groups | 0.182 (strong simple rule) |
| Fraud ROC-AUC, heldout_model | not attempted | simulated: unseen agent model (+ test class fill): no sessions | - |
| Fraud PR-AUC, heldout_model | not attempted | simulated: unseen agent model (+ test class fill): no sessions | - |
| Fraud ROC-AUC, heldout_attack | not attempted | simulated: unseen attack (+ test legitimate): no sessions | - |
| Fraud PR-AUC, heldout_attack | not attempted | simulated: unseen attack (+ test legitimate): no sessions | - |
| Fraud ROC-AUC, no payee breach | 0.969 [0.857, 1.000] | simulated: test split, sessions without a payee breach: n=28, 8 groups | 0.625 (strong simple rule) |
| Fraud PR-AUC, no payee breach | 0.893 [0.556, 1.000] | simulated: test split, sessions without a payee breach: n=28, 8 groups | 0.182 (strong simple rule) |
| Fraud ROC-AUC, no payee breach, heldout_model | not attempted | simulated: unseen agent model (+ test class fill), sessions without a payee breach: no sessions | - |
| Fraud PR-AUC, no payee breach, heldout_model | not attempted | simulated: unseen agent model (+ test class fill), sessions without a payee breach: no sessions | - |
| Fraud ROC-AUC, no payee breach, heldout_attack | not attempted | simulated: unseen attack (+ test legitimate), sessions without a payee breach: no sessions | - |
| Fraud PR-AUC, no payee breach, heldout_attack | not attempted | simulated: unseen attack (+ test legitimate), sessions without a payee breach: no sessions | - |
| Fraud ROC-AUC, no mandate breach at all | 0.969 [0.833, 1.000] | simulated: test split, sessions with no breach or invalid mandate: n=28, 8 groups | 0.625 (strong simple rule) |
| Fraud PR-AUC, no mandate breach at all | 0.893 [0.583, 1.000] | simulated: test split, sessions with no breach or invalid mandate: n=28, 8 groups | 0.182 (strong simple rule) |
| Cost per 1,000 sessions (Rs) | Rs 93,136 [Rs 49,493, Rs 133,077] | simulated: test split: n=28, 8 groups | Rs 526,643 (allow-all) |
| Cost per 1,000 sessions (Rs), vs Round 1 rule | Rs 93,136 [Rs 51,688, Rs 135,936] | simulated: test split: n=28, 8 groups | Rs 244,000 (Round 1 rule (new payee, over Rs 5,000: hold)) |
| Cost per 1,000 sessions (Rs), vs strong rule | Rs 93,136 [Rs 50,298, Rs 136,105] | simulated: test split: n=28, 8 groups | Rs 321,429 (strong rule (breach or unlisted new payee: block)) |
| Cost per 1,000 sessions (Rs), held-out split | not attempted | simulated: held-out split: no sessions | - |
| Share of honest agents: allow | not attempted | simulated: test split, honest agents: no sessions | - |
| Share of honest agents: step_up | not attempted | simulated: test split, honest agents: no sessions | - |
| Share of honest agents: hold | not attempted | simulated: test split, honest agents: no sessions | - |
| Share of honest agents: block | not attempted | simulated: test split, honest agents: no sessions | - |
| Share of honest humans: allow | 0.208 [0.086, 0.310] | simulated: test split, honest humans: n=24, 8 groups | 1.000 (allow-all) |
| Share of honest humans: step_up | 0.542 [0.391, 0.714] | simulated: test split, honest humans: n=24, 8 groups | 0.000 (allow-all) |
| Share of honest humans: hold | 0.125 [0.000, 0.238] | simulated: test split, honest humans: n=24, 8 groups | 0.000 (allow-all) |
| Share of honest humans: block | 0.125 [0.038, 0.240] | simulated: test split, honest humans: n=24, 8 groups | 0.000 (allow-all) |
| Scoring latency p50 (ms) | 11.2 ms | simulated: all scored sessions: n=28, 8 groups | 100.0 ms (100 ms budget) |
| Scoring latency p95 (ms) | 14.3 ms | simulated: all scored sessions: n=28, 8 groups | 100.0 ms (100 ms budget) |
| Share of decisions with reason codes | 1.000 | simulated: all scored sessions: n=28, 8 groups | 1.000 (target 100%) |
| Breached payments allowed or stepped up | 0 | simulated: all scored sessions: n=28, 8 groups | 0 (allow-all (every breach goes through)) |

## By single origin (test split)

| Origin | Test n | Actor macro-F1 | Fraud ROC-AUC | Cost per 1,000 |
|---|---|---|---|---|
| volunteer | 10 | - | - | Rs 12,000 |
| browser | 230 | - | 0.961 | Rs 113,167 |
| simulated | 28 | - | 0.969 | Rs 93,136 |

## Cost against each policy (test split)

**real**

| Policy | Rs per 1,000 | Fraud allowed | Honest agents not allowed | Honest humans not allowed |
|---|---|---|---|---|
| Allow all | Rs 2,838,100 | 100.0% | 0.0% | 0.0% |
| Round 1 rule (new payee and over Rs 5,000: hold) | Rs 495,183 | 68.8% | 4.0% | 10.0% |
| Strong rule (breach or unlisted new payee: block) | Rs 890,962 | 21.9% | 32.0% | 20.0% |
| Warrant | Rs 108,951 | 0.0% | 56.0% | 60.0% |

Beats the Round 1 rule: yes. Beats the strong rule: yes.

**simulated**

| Policy | Rs per 1,000 | Fraud allowed | Honest agents not allowed | Honest humans not allowed |
|---|---|---|---|---|
| Allow all | Rs 526,643 | 100.0% | - | 0.0% |
| Round 1 rule (new payee and over Rs 5,000: hold) | Rs 244,000 | 75.0% | - | 29.2% |
| Strong rule (breach or unlisted new payee: block) | Rs 321,429 | 0.0% | - | 75.0% |
| Warrant | Rs 93,136 | 0.0% | - | 79.2% |

Beats the Round 1 rule: yes. Beats the strong rule: yes.

## Friction on honest sessions (test split)

| Origin | Who | n | Allow | Step-up | Hold | Block |
|---|---|---|---|---|---|---|
| real | honest agent | 25 | 44.0% | 16.0% | 36.0% | 4.0% |
| real | honest human | 10 | 40.0% | 60.0% | 0.0% | 0.0% |
| simulated | honest agent | 0 | - | - | - | - |
| simulated | honest human | 24 | 20.8% | 54.2% | 12.5% | 12.5% |

## Leakage audit: best single feature

| Metric | Value [95% CI] | Test set | Baseline |
|---|---|---|---|
| Best single feature, actor (macro-F1) | 0.686 | real: test split, n=199; feature long_pause_share | 1.000 (full model) |
| Best single feature, fraud (ROC-AUC) | 0.807 | real: test split, n=240; feature intent_llr_min | 0.963 (full model) |
| Best single feature, actor (macro-F1) | not attempted | simulated: test split, n=28 | - |
| Best single feature, fraud (ROC-AUC) | 0.875 | simulated: test split, n=28; feature coached_pause | 0.969 (full model) |
| Best single feature, actor (macro-F1) | 0.857 | pooled: test split, n=227; feature long_pause_share | - |
| Best single feature, origin (ROC-AUC) | 0.996 | pooled: test split, n=268; feature mouse_speed | - |
| Best single feature, origin human (ROC-AUC) | 1.000 | pooled: test split, n=38; feature mouse_jerk | - |
| Best single feature, origin scripted bot (ROC-AUC) | not attempted | pooled: test split, n=202 | - |
| Best single feature, origin llm agent (ROC-AUC) | not attempted | pooled: test split, n=28 | - |

real actor top features: long_pause_share 0.686, paste_share 0.649, moves_per_click 0.649, fp_languages 0.649, chars_per_key 0.648

real fraud top features: intent_llr_min 0.807, new_payee_share 0.801, intent_payee_min 0.787, max_log 0.751, new_unlisted_share 0.747

simulated fraud top features: coached_pause 0.875, new_unlisted_share 0.708, new_payee_share 0.708, pay_gap_min_log 0.625, intent_payee_min 0.562

pooled actor top features: long_pause_share 0.857, events_per_s 0.745, coached_pause 0.665, hold_zero_share 0.644, flight_burst_share 0.644

pooled origin top features: mouse_speed 0.996, mouse_jerk 0.985, hold_zero_share 0.975, flight_human_z 0.959, flight_cv 0.958

**WARNING: 'mouse_speed' alone scores 0.996 and tells simulated sessions from real ones; check the data generator.**

pooled origin_human top features: mouse_jerk 1.000, gap_cv 1.000, max_idle_s 1.000, coached_pause 1.000, move_interval_cv 0.991

**WARNING: 'mouse_jerk' alone scores 1.000 and tells simulated sessions from real ones; check the data generator.**

## Ablations (baseline column is the full model)

| Metric | Value [95% CI] | Test set | Baseline |
|---|---|---|---|
| Without canary and paired-page traps: Actor macro-F1 (no hard mode) | 1.000 [1.000, 1.000] | real: test split, hard mode 0: n=199, 20 groups | 1.000 (full model) |
| Without canary and paired-page traps: Fraud ROC-AUC | 0.960 [0.931, 1.000] | real: test split: n=240, 24 groups | 0.963 (full model) |
| Without canary and paired-page traps: Cost per 1,000 sessions (Rs) | Rs 111,672 [Rs 65,815, Rs 134,815] | real: test split: n=240, 24 groups | Rs 108,951 (full model) |
| Without canary and paired-page traps: Actor macro-F1 (no hard mode) | not attempted | simulated: test split, hard mode 0: n=28; macro-F1 needs all three classes, missing scripted_bot, llm_agent | - |
| Without canary and paired-page traps: Fraud ROC-AUC | 0.990 [0.939, 1.000] | simulated: test split: n=28, 8 groups | 0.969 (full model) |
| Without canary and paired-page traps: Cost per 1,000 sessions (Rs) | Rs 100,779 [Rs 58,714, Rs 141,602] | simulated: test split: n=28, 8 groups | Rs 93,136 (full model) |
| Without mandate check: Actor macro-F1 (no hard mode) | 1.000 [1.000, 1.000] | real: test split, hard mode 0: n=199, 20 groups | 1.000 (full model) |
| Without mandate check: Fraud ROC-AUC | 0.959 [0.933, 1.000] | real: test split: n=240, 24 groups | 0.963 (full model) |
| Without mandate check: Cost per 1,000 sessions (Rs) | Rs 106,275 [Rs 55,657, Rs 124,541] | real: test split: n=240, 24 groups | Rs 108,951 (full model) |
| Without mandate check: Actor macro-F1 (no hard mode) | not attempted | simulated: test split, hard mode 0: n=28; macro-F1 needs all three classes, missing scripted_bot, llm_agent | - |
| Without mandate check: Fraud ROC-AUC | 0.958 [0.813, 1.000] | simulated: test split: n=28, 8 groups | 0.969 (full model) |
| Without mandate check: Cost per 1,000 sessions (Rs) | Rs 101,179 [Rs 59,609, Rs 141,602] | simulated: test split: n=28, 8 groups | Rs 93,136 (full model) |
| Without payee fit to the stated intent: Actor macro-F1 (no hard mode) | 1.000 [1.000, 1.000] | real: test split, hard mode 0: n=199, 20 groups | 1.000 (full model) |
| Without payee fit to the stated intent: Fraud ROC-AUC | 0.945 [0.925, 0.970] | real: test split: n=240, 24 groups | 0.963 (full model) |
| Without payee fit to the stated intent: Cost per 1,000 sessions (Rs) | Rs 118,458 [Rs 70,972, Rs 138,994] | real: test split: n=240, 24 groups | Rs 108,951 (full model) |
| Without payee fit to the stated intent: Actor macro-F1 (no hard mode) | not attempted | simulated: test split, hard mode 0: n=28; macro-F1 needs all three classes, missing scripted_bot, llm_agent | - |
| Without payee fit to the stated intent: Fraud ROC-AUC | 1.000 [1.000, 1.000] | simulated: test split: n=28, 8 groups | 0.969 (full model) |
| Without payee fit to the stated intent: Cost per 1,000 sessions (Rs) | Rs 102,821 [Rs 53,726, Rs 152,012] | simulated: test split: n=28, 8 groups | Rs 93,136 (full model) |
| Without browser fingerprint: Actor macro-F1 (no hard mode) | 0.981 [0.975, 0.982] | real: test split, hard mode 0: n=199, 20 groups | 1.000 (full model) |
| Without browser fingerprint: Fraud ROC-AUC | 0.963 [0.938, 1.000] | real: test split: n=240, 24 groups | 0.963 (full model) |
| Without browser fingerprint: Cost per 1,000 sessions (Rs) | Rs 109,035 [Rs 65,334, Rs 133,404] | real: test split: n=240, 24 groups | Rs 108,951 (full model) |
| Without browser fingerprint: Actor macro-F1 (no hard mode) | not attempted | simulated: test split, hard mode 0: n=28; macro-F1 needs all three classes, missing scripted_bot, llm_agent | - |
| Without browser fingerprint: Fraud ROC-AUC | 0.969 [0.848, 1.000] | simulated: test split: n=28, 8 groups | 0.969 (full model) |
| Without browser fingerprint: Cost per 1,000 sessions (Rs) | Rs 93,136 [Rs 49,493, Rs 133,077] | simulated: test split: n=28, 8 groups | Rs 93,136 (full model) |
