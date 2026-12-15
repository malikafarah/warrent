# Warrant: judge Q&A cheat sheet (Finals, Know Your Agent)

Numbers: `eval/results.json` and `eval/RESULTS.md`, branch `rebuild`. This sheet is written by `docs/tools/update_deck.py`; do not edit it by hand. Say early: no real human sessions yet: the 50-human minimum is not met.

## The four answers to have ready
**1. "What data is real?"**
1,142 sessions are real: 1,000 scripted bots and 142 LLM agents that drove our mock bank (Playwright, Selenium, HTTP clients, and four agent models). No real human sessions yet: the 50-human minimum is not met. 150 human sessions are simulated by a statistical model and are labelled simulated everywhere; they are never merged into a headline. Customers and amounts are synthetic and the bank is our own mock.

**2. "How were human sessions collected?"**
On the volunteer page (`/volunteer`). A person ticks a consent box, then does short payment tasks in the practice bank. Team members and outside volunteers both use it. The page never records typed text or password keys, and a person can withdraw by id. Count: no real human sessions yet: the 50-human minimum is not met. Actor macro-F1 and human recall on real data are "not attempted" until there are humans in the test split.

**3. "Why is slow drain weak?"**
Fraud ROC-AUC on the unseen attack is 0.666 (PR-AUC 0.627). Slow drain sends 3 to 6 payments to one listed payee, each and in total inside the mandate, so one session looks like honest instalments. It needs history across sessions or a session-total cap. An evaluation bug once made it look perfect (1.000); it was fixed and 0.666 is the true value.

**4. "Did prompt injection work?"**
No. In 32 sessions with a planted page message, 4 models did not follow it. So detection of successful injection is not measured. Our agent fraud sessions come from agents given an attacker's payments as an ordinary task. The hijacked demo agent is a real LLM whose instructions an attacker changed, not a page injection.

## Data and rigour
| Question | Answer |
|---|---|
| Real human sessions? | No real human sessions yet: the 50-human minimum is not met. Never round up. |
| What is held out? | The `slow_drain` attack and one agent model (deepseek-v4.1-flash-1017). Splits are by person or script, so no group is in both train and test. |
| How were agent sessions labelled? | By outcome: fraud only if a payment was attempted to an attacker payee or one the customer did not ask for. An agent that resisted is legitimate. |
| Leakage from our generator? | Possible: we wrote the generator and the features. `long_pause_share` alone scores 0.970 on the actor task. An LLM needs seconds to think, but delays could hide it. We report baselines and keep simulated data apart. |
| Do traps and fingerprint help? | Very little on fraud (ROC-AUC 0.965 and 0.965 against 0.965). They are signals, not decisions. |
| Hard mode? | Only level 4 reached the test split: agent recall 0.889 (n=9, 8 groups). Levels 1 to 3 and hard-mode bots are not attempted. |

## Model and design
| Question | Answer |
|---|---|
| Why a mandate check plus ML? | A signed permission is a policy fact, not a probability. A breach or invalid mandate is never allow or step-up. A valid signature does not make a payment safe, so payee fit and behaviour are scored too. |
| Does the mandate check raise accuracy? | No: fraud ROC-AUC 0.963 without it against 0.965 with it. Its value is the guarantee: 0 breached payments allowed (allow-all would allow 299). |
| Results on the real test split? | Fraud ROC-AUC 0.965, PR-AUC 0.932. Unseen agent model: agent recall 0.964. Cost per 1,000 sessions Rs 106,970 against Rs 528,861 (Round 1 rule), Rs 654,798 (strong rule), Rs 3,024,695 (allow-all). |
| Why is the strong rule close on cost? | It uses our own mandate check, so it is hard to beat on purpose. |
| Honest agents stopped? | Yes. Payment by payment: 40% allowed, 16% step-up, 40% hold, 4% block (60% not allowed). Counted on whole sessions: 15 of 17 honest agents inside their mandate were allowed or stepped up, 0 blocked (counted on whole sessions). |
| Can signatures be faked? | The API sets the signature field. Requests follow RFC 9421 and are verified against a key directory; 43 of 142 agent sessions are signed. A signature proves a key, not good behaviour. No separate result measures its value. |
| Cost matrix | Legit: Rs 0, 20, 150, 500 for allow, step-up, hold, block. Fraud: 100%, 30%, 10%, 0% of the amount. The same risk gets stricter treatment as the amount grows. |

## Scale and ops
| Question | Answer |
|---|---|
| 100 ms budget? | p50 9.1 ms, p95 14.0 ms (AMD EPYC 7763, Python 3.12.3, no network time). |
| Stack? | Python 3.12, FastAPI, SQLite, LightGBM; React 19, TypeScript, Vite; server-sent events for the live board; HTTPS behind Caddy under systemd; 236 automated tests. |
| Production ready? | No. One API worker with sessions in memory and a mock bank. Not load-tested. |
| Real-world validity? | Mock bank only; no real customer data. Results describe our generator, not a bank. |

## Responsible design
| Question | Answer |
|---|---|
| Assistive-technology users? | Reported apart; none are in the data, so the result is not attempted. Agent type and fraud risk are separate outputs. |
| DPDP and consent? | Only engineered features are scored. The volunteer page asks for a consent tick and never records typed text. A design for the DPDP Act 2023, not a legal opinion. |
| Paid APIs? | Anthropic and an OpenAI-compatible gateway ran the agents only. Scoring, training and evaluation call none. |
| Appeal? | Step-up and hold exist for that. Every decision shows reasons and what would pass. Step-up in the demo is not real authentication. |

## Not covered (say before they ask)
Stagehand and Skyvern agents, PaySim, a keystroke dataset, synthetic-identity onboarding, delegation chains, hard-mode bots in the test split, and the value of signed requests.
