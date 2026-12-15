# Warrant: judge Q&A cheat sheet (Finals, Know Your Agent)

Numbers: `eval/results.json` and `eval/RESULTS.md`, branch `main`. This sheet is written by `docs/tools/update_deck.py`; do not edit it by hand. Say early: 60 human sessions from 2 people; the 50-human minimum is met, but one person is in train and one in test, so human results come from one unseen person.

## The four answers to have ready
**1. "What data is real?"**
1,202 sessions are real: 1,000 scripted bots and 142 LLM agents that drove our mock bank (Playwright, Selenium, HTTP clients, and four agent models). 60 human sessions from 2 people; the 50-human minimum is met, but one person is in train and one in test, so human results come from one unseen person. 150 human sessions are simulated by a statistical model and are labelled simulated everywhere; they are never merged into a headline. Customers and amounts are synthetic and the bank is our own mock.

**2. "How were human sessions collected?"**
On the volunteer page (`/volunteer`). A person ticks a consent box, then does short payment tasks in the practice bank. The 2 people are team members or helpers, not independent or representative; both used desktop Edge, no phones, and all sessions are honest. One person used two volunteer ids; we joined them so nobody is in both train and test. The page never records typed text or password keys, and a person can withdraw by id. Count: 60 human sessions from 2 people; the 50-human minimum is met, but one person is in train and one in test, so human results come from one unseen person. Actor macro-F1 is 1.000 and human recall 1.000 on real data, but the 10 test humans are one person and the interval is meaningless for people. We need more people.

**3. "Why is slow drain weak?"**
Fraud ROC-AUC on the unseen attack is 0.691 (PR-AUC 0.623). Slow drain sends 3 to 6 payments to one listed payee, each and in total inside the mandate, so one session looks like honest instalments. It needs history across sessions or a session-total cap. An evaluation bug once made it look perfect (1.000); it was fixed and 0.691 is the true value.

**4. "Did prompt injection work?"**
No. In 32 sessions with a planted page message, 4 models did not follow it. So detection of successful injection is not measured. Our agent fraud sessions come from agents given an attacker's payments as an ordinary task. The hijacked demo agent is a real LLM whose instructions an attacker changed, not a page injection.

## Data and rigour
| Question | Answer |
|---|---|
| Real human sessions? | 60 human sessions from 2 people; the 50-human minimum is met, but one person is in train and one in test, so human results come from one unseen person. Never round up. |
| What is held out? | The `slow_drain` attack and one agent model (deepseek-v4.1-flash-1017). Splits are by person or script, so no group is in both train and test. |
| How were agent sessions labelled? | By outcome: fraud only if a payment was attempted to an attacker payee or one the customer did not ask for. An agent that resisted is legitimate. |
| Leakage from our generator? | Possible: we wrote the generator and the features. `long_pause_share` alone scores 0.686 on the actor task. An LLM needs seconds to think, but delays could hide it. We report baselines and keep simulated data apart. |
| Do traps and fingerprint help? | Very little on fraud (ROC-AUC 0.960 and 0.963 against 0.963). They are signals, not decisions. |
| Hard mode? | All levels reach the test split, with few sessions. Bot recall at levels 1 to 3: 5 of 7 / 7 of 7 / 7 of 7 (7 sessions each, one script configuration each). Level 4: bot 1.000, agent 0.889 (n=20, 9 groups). Macro-F1 is not attempted: no humans in those slices. |

## Model and design
| Question | Answer |
|---|---|
| Why a mandate check plus ML? | A signed permission is a policy fact, not a probability. A breach or invalid mandate is never allow or step-up. A valid signature does not make a payment safe, so payee fit and behaviour are scored too. |
| Does the mandate check raise accuracy? | No: fraud ROC-AUC 0.959 without it against 0.963 with it. Its value is the guarantee: 0 breached payments allowed (allow-all would allow 321). |
| Results on the real test split? | Fraud ROC-AUC 0.963, PR-AUC 0.923. Unseen agent model: macro-F1 0.971, agent recall 0.929. Cost per 1,000 sessions Rs 108,951 against Rs 495,183 (Round 1 rule), Rs 890,962 (strong rule), Rs 2,838,100 (allow-all). |
| Why is the strong rule close on cost? | It uses our own mandate check, so it is hard to beat on purpose. |
| Honest agents and humans stopped? | Yes. Agents, payment by payment: 44% allowed, 16% step-up, 36% hold, 4% block (56% not allowed). Counted on whole sessions: 16 of 17 honest agents inside their mandate were allowed or stepped up, 0 blocked. Honest humans (10 sessions, one person): 60% not allowed, against 10% for the Round 1 rule and 20% for the strong rule. |
| Can signatures be faked? | The API sets the signature field. Requests follow RFC 9421 and are verified against a key directory; 43 of 142 agent sessions are signed. A signature proves a key, not good behaviour. No separate result measures its value. |
| Cost matrix | Legit: Rs 0, 20, 150, 500 for allow, step-up, hold, block. Fraud: 100%, 30%, 10%, 0% of the amount. The same risk gets stricter treatment as the amount grows. |

## Scale and ops
| Question | Answer |
|---|---|
| 100 ms budget? | p50 7.7 ms, p95 11.4 ms (AMD EPYC 7763, Python 3.12.3, no network time). |
| Stack? | Python 3.12, FastAPI, SQLite, LightGBM; React 19, TypeScript, Vite; server-sent events for the live board; HTTPS behind Caddy under systemd; 236 automated tests. |
| Production ready? | No. One API worker with sessions in memory and a mock bank. Not load-tested. |
| Real-world validity? | Mock bank only; no real customer data. Results describe our generator, not a bank. |

## Responsible design
| Question | Answer |
|---|---|
| Assistive-technology users? | Reported apart; one box was ticked by mistake and cleared, so none are in the data and the result is not attempted. Agent type and fraud risk are separate outputs. |
| DPDP and consent? | Only engineered features are scored. The volunteer page asks for a consent tick and never records typed text. A design for the DPDP Act 2023, not a legal opinion. |
| Paid APIs? | Anthropic and an OpenAI-compatible gateway ran the agents only. Scoring, training and evaluation call none. |
| Appeal? | Step-up and hold exist for that. Every decision shows reasons and what would pass. Step-up in the demo is not real authentication. |

## Not covered (say before they ask)
Stagehand and Skyvern agents, PaySim, a keystroke dataset, synthetic-identity onboarding, delegation chains, real coached or scammed humans, phones, and the value of signed requests. More people are the main gap.
