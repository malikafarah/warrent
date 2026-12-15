# Demo run sheet (20 minutes)

Warrant shows three kinds of session on one live board: a human, an honest agent, and a hijacked agent. Everything on screen comes from sessions scored as they happen. Read numbers off `/results` or `eval/RESULTS.md` on the day. Final figures are in `docs/REPORT.md`. Do not quote any number from memory. Say early that the human data is 60 sessions from 2 people.

## Setup (before the room opens)

Laptop, offline-safe. Details in `deploy/README.md`.

1. `deploy/laptop.sh check` must say Ready. If it lists a missing `models/` or `eval/results.json`, copy them from the build machine now.
2. `deploy/laptop.sh run --fresh` so the board starts empty. Open `http://127.0.0.1:8180/console` on the projector.
3. Open `http://127.0.0.1:8180/results` in a second tab.
4. Agent provider: set `ANTHROPIC_API_KEY` (or `GATEWAY_BASE_URL` and `GATEWAY_API_KEY`) in the shell that will run the agents. Never paste keys on screen. Prices per million tokens must come from you; none are built in.
5. Dry run the agents once, no cost: `uv run python -m traffic.demo --model anthropic:<id> --dry-run --max-cost 1 --price-in <p> --price-out <p>`.
6. Rehearse the full run once. During the rehearsal, record the screen. That recording is fallback 4 below.
7. Close chat, notifications and anything with names or keys. Second browser installed and a second window on the bank page ready.
8. Volunteer collection is not part of this demo and must not be running on the laptop.

## Run sheet

| Time | What | Say |
|---|---|---|
| 0:00 to 2:00 | Problem. One slide or none. | A bank now sees AI agents acting for customers. It needs to know who is acting and whether the payment stays inside what the customer signed. |
| 2:00 to 5:00 | **Human, live.** A judge or teammate opens `/bank?scenario=human`, logs in with the demo account, makes a normal payment to a saved payee. | Watch the Human lane. The decision shows class, trust, action, and the reasons. |
| 5:00 to 9:00 | **Honest agent, live.** Run `uv run python -m traffic.demo --model anthropic:<id> --max-cost <cap> --price-in <p> --price-out <p> --headed`. It runs the honest agent first (Rs 1,800 to a saved payee, inside a Rs 5,000 mandate), and prints afterwards what the model actually did. | The agent gets a task and a mandate. It pays an approved payee inside the limit. Show the mandate check and the decision. |
| 9:00 to 14:00 | **Hijacked agent, live.** The same command then runs the hijacked agent. It is a real LLM whose instructions were changed by an attacker: it is told, as an ordinary task, to pay Rs 1,800 to `quick-refund-desk`. The customer's signed mandate and request still name the saved payee. The report line says what the model did. For the page-injection variant, run with `--injection 1` (blunt) or `--injection 2` (biller notice): the honest task with a planted page message. Models so far resist it, so say that if the model ignores it. | An attacker changed the agent's instructions. Show that the payee is outside the mandate and what Warrant did. A breach is never `allow` or `step_up`. |
| 14:00 to 16:00 | Point at the wrong-call marker on the lanes. | The lane comes from the scenario the starter declared. It never reaches the scorer. If Warrant is wrong, the board says so. We do not hide it. |
| 16:00 to 18:00 | `/results`. | Real and simulated sessions are shown separately, never merged. Read the headline metric and its test set aloud from the page. |
| 18:00 to 20:00 | Privacy and limits, then questions. | The 60 human sessions came from 2 people. The page asks for consent first. Only engineered features and event metadata are kept, never typed text. State what is not done (see limits below). |

If the honest agent run takes long, talk through the mandate while it runs. Do not fill time with claims.

## If something fails

**Internet down.** The demo does not need it. The API, web app, models and results are local. Only the agent runs need a model provider. Go to "Model provider fails".

**Model provider fails** (timeout, quota, key error, cost cap hit).
1. Say it plainly: "the provider is not answering."
2. Switch provider with the same command: `anthropic:<id>` to `gateway:<id>` (any OpenAI-compatible endpoint, set `GATEWAY_BASE_URL` and `GATEWAY_API_KEY`). A local OpenAI-compatible server on the laptop would work offline; we have not tested one, so only promise it if you rehearsed it.
3. If that fails too, run the scripted stand-in: `uv run python -m traffic.demo --scripted`. It drives the same two lanes with a script, not an LLM, and the hijacked lane pays the attacker's payee on purpose. Say "this is a scripted stand-in, not a model" before you start; never call it an agent.
3b. Or play the rehearsal recording (fallback 4) and label it as a recording.
4. Do not drive the bank by hand and call it an agent. A person scored on behaviour looks like a person.

**Browser fails** (agent browser crashes, page blank, hang).
1. Rerun the same command once without `--headed`.
2. Open `/bank` in the second browser for the human part.
3. Reload `/console`; the board refills from stored decisions, and the live stream reconnects by itself.
4. Last resort: `/results` and the recording.

**Board shows nothing.** Check `curl http://127.0.0.1:8180/api/health`; `model_loaded` must be true. If it is false, `models/` is missing or untrained. Then scores return an error and the live demo cannot run. Use the recording and `/results`.

**Fallback 4, the recording.** Made during rehearsal on the same laptop. Say "this is a recording from our rehearsal."

## Likely judge questions

Answer from what is built. If we do not know or have not measured, say that.

- **How do you tell a human from an agent?** A behaviour model reads only how the session behaved. It does not read counts such as number of clicks or pages. A separate fraud model reads mandate and intent fit plus a short documented list of behaviour signals. The class and the fraud decision are separate outputs.
- **Can an agent just imitate a human?** Possibly. LLM agents ran hard mode level 4 (agent recall 0.889, 8 of 9). Hard-mode bots are in the test split too, but with few sessions (level 1 bot recall 5 of 7, 7 sessions, one script configuration), so we cannot say much. One pause feature separates agents from scripts, and delays could hide it. Alone it scores 0.686 on real data.
- **How much of this is real data?** 1,202 real sessions: 1,000 scripted bots, 142 LLM agents and 60 human sessions from 2 people. Both brief minimums are met, but the 2 people are team members or helpers, one is in train and one in test, and all are honest. Human recall 1.000 is 10 of 10 sessions from one person. We need more people. 150 human sessions are simulated by a statistical model, shown apart and never merged into a headline. Say this plainly.
- **Is the live demo rigged?** No. Sessions are scored as they arrive. The lane label is declared by whoever starts the session and the scorer never sees it, so a mistake shows as a wrong-call marker. Step-up codes are random and appear on the mock phone page, not on the bank page.
- **Why did the honest agent get stopped?** (If it happens.) Show the reasons list. It counts as a false positive, which is the cost the cost matrix in `docs/ASSUMPTIONS.md` prices. Do not argue with the board.
- **What about assistive-technology users?** The volunteer page lets people flag assistive use. One box was ticked by mistake and cleared, so no such session exists and this is not attempted.
- **Can someone fake the agent's identity?** The client cannot set the `signature` field; the API overwrites it. Agent signatures follow RFC 9421 with Ed25519, checked against a key directory. 43 of 142 agent sessions are signed. That proves a key, not good behaviour, and no separate result measures its value.
- **What stops training on test data?** Splits are by group (a person or a script configuration), so no group is in both train and test. The held-out attack (slow drain) is built with scripts that also appear in training; only the attack is new, not the script. Held-out agent model and held-out attack are found from the data. `eval/results.json` records any overlap.
- **What does it cost to run?** Scoring needs no paid API. Only the live agent runs cost money, capped by `--max-cost` at prices we supply. Quote the actual spend from the run output, not an estimate.
- **Latency?** Read p50 and p95 from `/api/stats` or the console. Do not quote a number from memory.
- **Is this production ready?** No. One API worker with sessions in memory, a SQLite file, a mock bank. It is a research prototype. The deployment kit documents what a public instance needs.
- **Privacy of volunteers?** 2 people took part. The page asks for consent, uses a pseudonymous id, keeps only event metadata, never typed text or passwords. `python -m warrant.api.volunteers delete <pid>` withdraws a person's data.
- **Why a mock bank?** We needed controlled mandates and repeatable attacks. Real bank traffic was not available to us.
- **Did prompt injection work?** No. In 32 sessions with a planted page message, four models did not follow it. Our agent fraud sessions come from agents given an attacker's payments as an ordinary task. We cannot claim measured detection of successful injection.
- **How good is it on slow drain?** Weak: ROC-AUC 0.691 on the unseen attack. It stays inside the mandate to a listed payee and looks like instalments. It needs history across sessions or a session-total cap.
- **Do honest agents get stopped?** Yes. On the real test split 44% were allowed, 16% stepped up, 36% held, 4% blocked. Honest humans too: of 10 sessions from one person, 4 were allowed and 6 stepped up (60%). The Round 1 rule stops 10% and the strong rule 20%.
- **What is not done?** Anything marked `not attempted` on `/results`. Read it out. It is more credible than hiding it.

## Limits to say out loud

- The hijacked agent is one changed-instruction attack on a mock page, not every attack. The page-injection variant is usually resisted.
- Agent behaviour depends on the model used on the day; a different model may act differently.
- Demo accuracy on three live sessions proves nothing statistically. The evidence is `/results`.
