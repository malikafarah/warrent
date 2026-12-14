# Warrant - evaluation results

Data is the synthetic stand-in set from `warrant/generate.py`; rerun on real sessions for headline numbers.

Train 799 · test 265 · held-out 110 (unseen tool: skyvern, unseen attack: slow_drain). Split grouped by person/script.

## 1 Who is acting

| Slice | n | macro-F1 | recall human | recall bot | recall agent |
|---|---|---|---|---|---|
| Test (known tools, no hard mode) | 228 | 1.000 | 1.00 | 1.00 | 1.00 |
| Unseen tool: skyvern | 70 | 1.000 | – | – | 1.00 |
| Hard mode level 1 | 10 | 1.000 | – | 1.00 | 1.00 |
| Hard mode level 2 | 9 | 1.000 | – | 1.00 | 1.00 |
| Hard mode level 3 | 7 | 1.000 | – | 1.00 | 1.00 |
| Hard mode level 4 | 11 | 1.000 | – | 1.00 | 1.00 |
| Real browser sessions (bots/collect.py) | 10 | 1.000 | – | 1.00 | 1.00 |

Sessions flagged `unknown_automation`: 0

## 2 Fraud
| Slice | n | fraud | ROC-AUC | PR-AUC |
|---|---|---|---|---|
| Test (seen attacks) | 265 | 56 | 0.992 | 0.972 |
| All non-train incl. held-out | 375 | 116 | 0.990 | 0.975 |
| Unseen attack slow_drain vs. all legit test | 299 | 40 | 0.991 | 0.894 |
| Unseen tool skyvern | 70 | 20 | 0.977 | 0.954 |

## 3 Cost (₹ per 1,000 sessions, lower is better)
| Policy | ₹ / 1,000 | fraud allowed | honest agents stopped or stepped up |
|---|---|---|---|
| Allow all | 3,140,280 | 116 | 0% |
| Simple rule (new payee & amount > ₹5,000 → hold) | 667,610 | 73 | 10% |
| Block all bots/agents | 1,492,000 | 9 | 100% |
| **Warrant** | 33,929 | 0 | 80% |

Mandate breaches allowed by Warrant: 0 (must be 0)

Action mix for Warrant: step_up 159, block 104, allow 85, hold 27

## 4 Speed and explanations

- Scoring latency (this container's CPU): p50 **26.6 ms**, p95 **39.5 ms** (target < 100 ms)
- Decisions with at least one reason: **100%** (target 100%)
- Non-allow decisions with a 'would pass' statement: **100%**

## 5 Ablations (fraud model retrained without the part)
| Removed | ROC-AUC (all non-train) | PR-AUC | ₹ / 1,000 |
|---|---|---|---|
| nothing (full model) | 0.990 | 0.975 | 33,715 |
| traps (canary + paired page) | 0.990 | 0.978 | 36,861 |
| mandate check | 0.978 | 0.944 | 45,622 |
| payee fit (intent-fit) | 0.988 | 0.963 | 34,441 |
| fingerprint | 0.991 | 0.977 | 34,369 |
