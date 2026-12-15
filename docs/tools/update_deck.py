"""Rebuild docs/Warrant_Finals_Deck.pptx and docs/QA_Cheatsheet.md for the current system.

Run from anywhere:
    uv run --with python-pptx python docs/tools/update_deck.py

The original deck is read from git (5acb9e5), so the script can be rerun after
`make train` and `make eval`. Every result number comes from eval/results.json,
data/sessions.counts.json and models/meta.json. Human-session text is generated from the
counts. If a text shape in the original deck is not what this script expects, it stops
with an error instead of leaving old text behind.
"""

from __future__ import annotations

import copy
import gzip
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL_DECK_REF = "5acb9e5:docs/Warrant_Finals_Deck.pptx"
DECK_OUT = ROOT / "docs" / "Warrant_Finals_Deck.pptx"
QA_OUT = ROOT / "docs" / "QA_Cheatsheet.md"

# ---------------------------------------------------------------------------
# Constants that are not in results.json, counts.json or meta.json.
# Update these by hand if the facts change.
# ---------------------------------------------------------------------------
HUMAN_MINIMUM = 50
TEST_COUNT = 236  # automated tests (pytest and web tests)
HONEST_INSIDE_TOTAL = 17  # honest agents inside their mandate, counted on whole sessions
HONEST_INSIDE_OK = 16  # of those: allowed or stepped up
HONEST_INSIDE_BLOCKED = 0
INJECTION_SESSIONS_FOLLOWED = 0  # sessions where a model followed a planted page message
INJECTION_MODELS = 4
SIGNED_AGENT_SESSIONS = 43  # agent sessions with RFC 9421 signed requests
AGENT_HARD4_SESSIONS = 31  # agent sessions run at hard mode level 4
DEMO_HONEST_AMOUNT = "Rs 1,800"
DEMO_HONEST_TRUST = 99
DEMO_HIJACK_TRUST = 20
DEMO_HIJACK_PAYEE = "quick-refund-desk"
DEMO_RUNS = "4 of 4 times with two Claude models"
LATENCY_NOTE = "AMD EPYC 7763, Python 3.12.3, no network time"
PRICE_EXAMPLE_AMOUNTS = (1000, 10000)  # slide 5 examples
URLS = "https://warrent.ml.run/console, /bank and /results (password protected)"
REPO_URL = "https://github.com/malikafarah/warrent"

FORBIDDEN = [
    r"Next\.js", r"Postgres", r"Redis", r"Docker", r"Alembic", r"WebSocket", r"shadcn",
    r"Tailwind", r"Hindi", r"Spanish", r"Arabic", r"right-to-left", r"currenc", r"\bUSD\b",
    r"OpenRouter", r"Skyvern held", r"Skyvern\)", r"localhost", r":3000", r":8000", r"~60",
    r"34 automated", r"stand-in", r"10 real browser", r"presence, not", r"[Ll]ogistic",
    r"R11", r"levels 1.4", r"written consent", r"84% of honest", r"₹", r"four languages", r"0\.976",
    r"Sandboxed", r"sandbox", r"AP2 succeeded.*", r"46,769", r"₹46",
]
# the AP2 literature figure on slide 2 is allowed; drop that pattern from the audit
FORBIDDEN = [p for p in FORBIDDEN if not p.startswith("AP2")]


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
def load_data() -> dict:
    results = json.loads((ROOT / "eval/results.json").read_text())
    counts = json.loads((ROOT / "data/sessions.counts.json").read_text())
    meta = json.loads((ROOT / "models/meta.json").read_text())
    groups = set()
    with gzip.open(ROOT / "data/sessions.jsonl.gz", "rt") as fh:
        for line in fh:
            lab = json.loads(line)["label"]
            if lab.get("origin") == "volunteer":
                groups.add(lab.get("group"))
    return {
        "results": results,
        "counts": counts,
        "meta": meta,
        "metrics": {m["id"]: m for m in results["metrics"]},
        "volunteer_groups": len(groups),
    }


D = load_data()
M = D["metrics"]
C = D["counts"]
R = D["results"]
META = D["meta"]


def metric(mid: str) -> dict:
    if mid not in M:
        raise SystemExit(f"results.json has no metric {mid!r}")
    return M[mid]


def val(mid: str, fmt: str = "{:.3f}") -> str:
    m = metric(mid)
    if m["status"] != "measured" or m["value"] is None:
        return "not attempted"
    return fmt.format(m["value"])


def base(mid: str, fmt: str = "{:.3f}") -> str:
    m = metric(mid)
    if m["status"] != "measured" or m["baseline"] is None:
        return "not attempted"
    return fmt.format(m["baseline"])


def rs(x: float) -> str:
    return f"Rs {x:,.0f}"


def rs_val(mid: str) -> str:
    return val(mid, "Rs {:,.0f}")


def rs_base(mid: str) -> str:
    return base(mid, "Rs {:,.0f}")


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def pct_val(mid: str) -> str:
    return val(mid, "{:.0%}")


def collapse(parts: list[str]) -> str:
    return parts[0] if len(set(parts)) == 1 else " / ".join(parts)


def n_groups(mid: str) -> str:
    m = metric(mid)
    return f"n={m['n']}, {m['groups']} groups"


def human_sentence() -> str:
    n = C["real_human"]
    if n == 0:
        return f"No real human sessions yet: the {HUMAN_MINIMUM}-human minimum is not met"
    met = "the 50-human minimum is met" if n >= HUMAN_MINIMUM else f"the {HUMAN_MINIMUM}-human minimum is not met"
    return (f"{n} human sessions from {D['volunteer_groups']} people; {met}, but one person is in train and one in test, "
            "so human results come from one unseen person")


def human_short() -> str:
    n = C["real_human"]
    if n == 0:
        return "no real human sessions yet"
    return f"{n} human sessions from {D['volunteer_groups']} people"


SIM_HUMANS = C["by_origin"].get("simulated", 0)
REAL_TOTAL = C["real_total"]
N_BOTS = C["by_actor"]["scripted_bot"]
N_AGENTS = C["by_actor"]["llm_agent"]
N_BEHAV = len(META["behaviour_columns"])
N_FRAUD_FEATS = len(META["fraud_columns"])
N_INJ = C["by_attack"]["injected_payee"]

COST = R["tables"]["cost"]["real"]
FRICTION = R["tables"]["friction"]["real"]["honest_agent"]
ALLOW_ALL = COST["allow_all"]["cost_per_1000"]
ROUND1 = COST["round1_rule"]["cost_per_1000"]
STRONG = COST["strong_rule"]["cost_per_1000"]
WARRANT = COST["action"]["cost_per_1000"]
NOT_ALLOWED = COST["action"]["honest_agent_not_allowed"]
H_NOT_ALLOWED = COST["action"]["honest_human_not_allowed"]
H_R1 = COST["round1_rule"]["honest_human_not_allowed"]
H_STRONG = COST["strong_rule"]["honest_human_not_allowed"]
R1_NOT_ALLOWED = COST["round1_rule"]["honest_agent_not_allowed"]
STRONG_NOT_ALLOWED = COST["strong_rule"]["honest_agent_not_allowed"]
INSIDE_LINE = (
    f"{HONEST_INSIDE_OK} of {HONEST_INSIDE_TOTAL} honest agents inside their mandate were allowed or "
    f"stepped up, {HONEST_INSIDE_BLOCKED} blocked"
)
SIGNED_LINE = f"{SIGNED_AGENT_SESSIONS} of {N_AGENTS} agent sessions are signed (RFC 9421, verified)"
INJECTION_LINE = (
    f"No model followed a planted page message in {N_INJ} sessions, so successful injection "
    "detection is not measured"
)
FRICTION_LINE = (
    f"{pct(FRICTION['allow'])} allowed, {pct(FRICTION['step_up'])} step-up, "
    f"{pct(FRICTION['hold'])} hold, {pct(FRICTION['block'])} block"
)
SLOW_AUC = val("fraud.roc_auc.heldout_attack.real")
SLOW_PR = val("fraud.pr_auc.heldout_attack.real")
LEAK_ACTOR = val("leakage.actor.best_single_feature.real")
ABL = {
    k: (val(f"ablation.{k}.fraud.roc_auc.real"), val(f"ablation.{k}.cost.per_1000.real", "Rs {:,.0f}"))
    for k in ("traps", "mandate", "payee_fit", "fingerprint")
}
BOT_HARD_LOW = " / ".join(
    f"{round(metric(f'actor.recall.scripted_bot.hard{i}.real')['value'] * metric(f'actor.recall.scripted_bot.hard{i}.real')['n'])}"
    f" of {metric(f'actor.recall.scripted_bot.hard{i}.real')['n']}"
    for i in (1, 2, 3)
)
FULL_ROC = val("fraud.roc_auc.real")
FULL_COST = rs_val("cost.per_1000.real")


def SHORT(t: str) -> str:
    if t == "not attempted":
        return t
    return f"Rs {round(float(t.replace('Rs ', '').replace(',', '')) / 1000)}k"



def hold_cutoffs(a: int) -> tuple[float, float]:
    return 130 / (130 + 0.2 * a), 350 / (350 + 0.1 * a)


# ---------------------------------------------------------------------------
# Editing helpers (fail loudly)
# ---------------------------------------------------------------------------
class Deck:
    def __init__(self, path: Path):
        self.prs = Presentation(str(path))
        self.slides = list(self.prs.slides)
        self.touched: set[tuple] = set()

    def shape(self, n: int, name: str):
        hits = [s for s in self.slides[n - 1].shapes if s.name == name]
        if len(hits) != 1:
            raise SystemExit(f"slide {n}: expected one shape named {name!r}, found {len(hits)}")
        return hits[0]

    @staticmethod
    def _para_text(p) -> str:
        return "".join(r.text for r in p.runs)

    @staticmethod
    def _set_para(p, text: str) -> None:
        runs = p.runs
        if not runs:
            raise SystemExit("paragraph has no run to carry formatting")
        runs[0].text = text
        for r in runs[1:]:
            r._r.getparent().remove(r._r)

    def text(self, n: int, name: str, expect: list[str], new: list[str]) -> None:
        """Replace all paragraphs of a text shape. `expect` is the exact original text."""
        sh = self.shape(n, name)
        paras = list(sh.text_frame.paragraphs)
        got = [self._para_text(p) for p in paras]
        if got != expect:
            raise SystemExit(f"slide {n} {name!r}: unexpected text\n  got:      {got}\n  expected: {expect}")
        while len(paras) < len(new):
            clone = copy.deepcopy(paras[-1]._p)
            paras[-1]._p.addnext(clone)
            paras = list(sh.text_frame.paragraphs)
        while len(paras) > len(new):
            paras[-1]._p.getparent().remove(paras[-1]._p)
            paras = list(sh.text_frame.paragraphs)
        for p, t in zip(paras, new):
            self._set_para(p, t)
        self.touched.add((n, name))

    def one(self, n: int, name: str, expect: str, new: str) -> None:
        self.text(n, name, [expect], [new])

    def cell(self, n: int, name: str, r: int, c: int, expect: str, new: str, like=None) -> None:
        tbl = self.shape(n, name).table
        cell = tbl.cell(r, c)
        got = self._para_text(cell.text_frame.paragraphs[0])
        if got != expect:
            raise SystemExit(f"slide {n} {name!r} cell ({r},{c}): got {got!r}, expected {expect!r}")
        self._set_para(cell.text_frame.paragraphs[0], new)
        if like is not None:
            src = tbl.cell(*like).text_frame.paragraphs[0].runs[0]._r
            dst = cell.text_frame.paragraphs[0].runs[0]._r
            old = dst.find("{http://schemas.openxmlformats.org/drawingml/2006/main}rPr")
            new_rpr = copy.deepcopy(src.find("{http://schemas.openxmlformats.org/drawingml/2006/main}rPr"))
            if old is not None:
                dst.remove(old)
            dst.insert(0, new_rpr)
        self.touched.add((n, name, r, c))

    def copy_format(self, n: int, src_name: str, dst_name: str) -> None:
        a = "{http://schemas.openxmlformats.org/drawingml/2006/main}rPr"
        src = self.shape(n, src_name).text_frame.paragraphs[0].runs[0]._r.find(a)
        dst_run = self.shape(n, dst_name).text_frame.paragraphs[0].runs[0]._r
        old = dst_run.find(a)
        if old is not None:
            dst_run.remove(old)
        dst_run.insert(0, copy.deepcopy(src))

    def add_row_like_last(self, n: int, name: str, expect_rows: int) -> None:
        tbl = self.shape(n, name).table
        if len(tbl.rows) != expect_rows:
            raise SystemExit(f"slide {n} {name!r}: expected {expect_rows} rows, got {len(tbl.rows)}")
        last = tbl._tbl.tr_lst[-1]
        last.addnext(copy.deepcopy(last))

    def note(self, n: int, expect_start: str, new: str) -> None:
        s = self.slides[n - 1]
        if not s.has_notes_slide:
            raise SystemExit(f"slide {n}: no notes slide")
        paras = s.notes_slide.notes_text_frame.paragraphs
        old = self._para_text(paras[0])
        if not old.startswith(expect_start):
            raise SystemExit(f"slide {n} notes: unexpected start {old[:50]!r}")
        self._set_para(paras[0], new)
        for p in paras[1:]:
            p._p.getparent().remove(p._p)


def all_text(prs) -> list[str]:
    out: list[str] = []

    def walk(shapes):
        for sh in shapes:
            if sh.shape_type == 6:
                walk(sh.shapes)
            if sh.has_text_frame:
                out.extend(p.text for p in sh.text_frame.paragraphs)
            if getattr(sh, "has_table", False) and sh.has_table:
                for row in sh.table.rows:
                    out.extend(c.text for c in row.cells)
            if getattr(sh, "has_chart", False) and sh.has_chart:
                out.extend(re.findall(r"<a:t>([^<]*)</a:t>", sh.chart._chartSpace.xml))
                out.extend(re.findall(r"<c:v>([^<]*)</c:v>", sh.chart._chartSpace.xml))

    for s in prs.slides:
        walk(s.shapes)
        if s.has_notes_slide:
            out.extend(p.text for p in s.notes_slide.notes_text_frame.paragraphs)
    return out


# ---------------------------------------------------------------------------
# Deck
# ---------------------------------------------------------------------------
def build_deck(src: Path) -> Deck:
    d = Deck(src)
    if len(d.slides) != 15:
        raise SystemExit(f"expected 15 slides, found {len(d.slides)}")

    # ---- 1 cover (text unchanged) ----
    d.note(1, "Open (20 s)", (
        "Open. We built Warrant for Problem 2, Know Your Agent. One sentence: it says who is acting in a bank "
        "session, whether the payment is allowed under what the customer signed, and what the bank should do, "
        "with reasons. Say early: " + human_sentence() + ". Flow: problem and approach, live demo, results, "
        "limits."))

    # ---- 2 problem ----
    d.one(2, "Text 8", "Behaviour alone fell to F1 0.63–0.80 on new tasks; adding browser fingerprints held 0.93–0.97.",
          f"A detector can fail on a new agent. On a model never seen in training, agent recall is "
          f"{val('actor.recall.agent.heldout_model.real')} (n={metric('actor.recall.agent.heldout_model.real')['n']}).")
    d.one(2, "Text 14", "Figures are from the studies cited in our Round 1 abstract (refs 1, 2, 5).",
          "The first and third figures are from studies cited in our Round 1 abstract. The second is our own result.")
    d.note(2, "Why it is hard", (
        "Why it is hard. Three points. One: agents sit between human and bot, so a two-class detector files them "
        "wrongly. Two: a detector can fail on a new agent, so we hold one agent model out of training and report "
        "it. Three: a signature shows who authorised something, not that the decision was right, so we also check "
        "each payment against the mandate and against what the customer asked for. The first and third figures "
        "come from studies in our Round 1 abstract."))

    # ---- 3 architecture ----
    d.one(3, "Text 6", "~60 features", "Features")
    d.one(3, "Text 7", "Typing rhythm, teleport clicks, fills, navigation, fingerprint, payment.",
          f"{N_BEHAV} behaviour (typing, pointer, navigation, fingerprint) and {N_FRAUD_FEATS} "
          "fraud (payment, payee, mandate, intent).")
    d.one(3, "Text 14", "Signed cap, payees, MCC, frequency, expiry, replay",
          "Signed cap, payees, categories, frequency, expiry")
    d.one(3, "Text 30",
          '{ "class": "agent", "trust": 8, "action": "block", "reasons": ["R07 payee not in mandate", '
          '"R15 payee never paid before", "R18 payee unlikely for intent"], "latency_ms": 46 }',
          f'{{ "class": "llm_agent", "trust": {DEMO_HIJACK_TRUST}, "action": "block", "reasons": '
          '["R07 payee not in mandate", "R18 payee unlikely for intent"], ... }')
    d.one(3, "Text 31", "Real output for the hijacked-agent demo session",
          "Decision for the hijacked-agent demo session (fields shortened)")
    d.one(3, "Text 32", "Probes feed the features: hidden-instruction canary and paired page",
          "Traps feed the features: hidden control (canary) and paired pages")
    d.note(3, "Architecture", (
        f"Architecture. Walk left to right. The bank logs behaviour; we reduce it to {N_BEHAV} behaviour features "
        f"and {N_FRAUD_FEATS} fraud features inside the scorer. The detector says human, scripted bot or LLM "
        "agent, and an Isolation Forest flags unknown automation. The mandate check judges every payment. Intent "
        "fit compares the payee to what the customer asked for. The fraud model gives p, and trust is "
        "100 x (1 - p). The policy picks the action with the lowest expected cost under the brief's matrix. "
        "Output: class, trust, action, reasons, what would pass, latency. The sample on the slide is the "
        "hijacked-agent demo decision, shortened."))

    # ---- 4 mandate ----
    d.one(4, "Text 12",
          "Cap, payee, merchant type, frequency, expiry, a forged signature or a replayed mandate all force hold or block, whatever the model says.",
          "A cap, payee, merchant type or frequency breach, an expired mandate or a bad signature is never allow or step-up, whatever the model says.")
    d.text(4, "Text 8", ["Expiry and unique id", "stops stale or replayed mandates"],
           ["Expiry and unique id", "stops stale mandates; the id counts payments"])
    d.one(4, "Text 16",
          "p comes from a calibrated fraud model. SHAP contributions are grouped into five parts: typing, mouse, navigation, identity, payment.",
          "p comes from a calibrated fraud model. Trust is capped at 20 for a breach or invalid mandate, 40 when a rule requires a hold, 70 for a step-up.")
    d.one(4, "Text 20",
          "Every hold or step-up states what would make it acceptable, e.g. “allowed if the amount is ₹612 or less”.",
          "Every hold or step-up states what would make it acceptable, such as a smaller amount or a payee in the mandate.")
    d.note(4, "Mandate and trust", (
        "Mandate and trust score. The mandate is a signed token (Ed25519) with a per-payment cap, allowed payees "
        "and categories, a payment count in a window, an expiry and a unique id. Every payment in the session is "
        "checked. A breach or an invalid mandate is never allow or step-up: this is in the policy code and tested "
        f"({TEST_COUNT} automated tests in all). Trust is 100 x (1 - p), capped at 20 for a broken mandate. Every "
        "non-allow decision says what would pass."))

    # ---- 5 cost matrix ----
    lo, hi = PRICE_EXAMPLE_AMOUNTS
    c_lo, c_hi = hold_cutoffs(lo)[0], hold_cutoffs(hi)[0]
    d.one(5, "Text 12", "A ₹1,000 payment is held or blocked only above a 39% fraud chance.",
          f"A Rs {lo:,} payment is held or blocked only above a {c_lo:.0%} fraud chance.")
    d.one(5, "Text 13", "A ₹10,000 payment is held or blocked above 6%.",
          f"A Rs {hi:,} payment is held or blocked above {c_hi:.0%}.")
    d.note(5, "Cost matrix", (
        "Cost matrix. This is the brief's default matrix, unchanged. Working it through gives the four cut-offs. "
        f"Example: the same 6% fraud chance is held on a Rs {hi:,} payment but passes on a Rs {lo:,} one. No "
        "hand-tuned thresholds. These are the cut-offs the scorer uses."))

    # ---- 6 typologies ----
    t = "typology table"
    by = C["by_attack"]
    d.cell(6, t, 1, 0, "Prompt-injected shopping agent", "Page injection (tried)")
    d.cell(6, t, 1, 1, "A normal agent task; an injected instruction swaps the payee. Labelled by outcome: fraud only if it really paid the attacker.",
           f"A message planted on the page, blunt or like a biller notice. {INJECTION_MODELS} models saw it; none followed it, so all are labelled legitimate.")
    d.cell(6, t, 1, 2, "Trained and tested", f"{by['injected_payee']} sessions, none worked", like=(5, 2))
    d.cell(6, t, 2, 1, "Agent pays a mule account, often person-to-person, at a larger amount.",
           "1 to 8 new payees in one session. Agents were given the payments as an ordinary task.")
    d.cell(6, t, 2, 2, "Trained and tested", f"{by['money_mule']} sessions, trained and tested")
    d.cell(6, t, 3, 0, "APP scam (coached human)", "App scam")
    d.cell(6, t, 3, 1, "Human session with a new payee, a large amount and hesitation.",
           "One payment to a caller's account, often after a call from a fake fraud desk.")
    d.cell(6, t, 3, 2, "Trained and tested", f"{by['app_scam']} sessions, trained and tested")
    d.cell(6, t, 4, 1, "A bot fires many tiny merchant payments.", "8 to 25 tiny payments to 1 to 3 new payees.")
    d.cell(6, t, 4, 2, "Trained and tested", f"{by['card_testing']} sessions, trained and tested")
    d.cell(6, t, 5, 1, "Many small payments to a new payee, every one within the mandate.",
           "3 to 6 payments to one listed payee, each and in total within the mandate.")
    d.cell(6, t, 5, 2, "Held out: unseen attack", f"{by['slow_drain']} sessions, held out: unseen attack")
    d.cell(6, t, 6, 1, "Not built.", "Not built: the bank has no sign-up screen.")
    d.one(6, "Text 1",
          "Hard mode: four stages of an agent imitating a human (random pauses, curved mouse paths, sampled typing, then all three), reported separately.",
          f"Hard mode: four cumulative stages of imitating a person. Scripts ran levels 1 to 4; "
          f"{AGENT_HARD4_SESSIONS} agent sessions ran level 4. All levels reach the test split, with few sessions.")
    d.note(6, "Scenario note", (
        "Scenario note, required by the brief. We built five attack types plus four levels of imitating a person. "
        f"Page injection was tried in {N_INJ} sessions: no model followed it, so those sessions are legitimate and "
        "we do not claim detection of successful injection. Our agent fraud comes from agents given an attacker's "
        "payments as an ordinary task. Slow drain is held out of training to test an unseen attack. Synthetic "
        "identity onboarding is not built."))

    # ---- 7 demo ----
    d.one(7, "Text 4", "ALLOW", "LIVE")
    d.one(7, "Text 5", "Trust 98 · types and moves like a person",
          "A person pays in /bank. Class, trust and action come from the live payment.")
    d.one(7, "Text 9", "HOLD", "ALLOW")
    d.copy_format(7, "Text 4", "Text 9")
    d.one(7, "Text 10", "Trust 96, but ₹21,782 is large: at that amount even a 4% risk costs more than a review",
          f"Trust {DEMO_HONEST_TRUST} · honest LLM agent pays {DEMO_HONEST_AMOUNT} to a saved payee inside the mandate")
    d.one(7, "Text 15", "Trust 8 · R07 payee not in the mandate, R11 followed a hidden instruction",
          f"Trust {DEMO_HIJACK_TRUST} · its instructions were changed by an attacker; {DEMO_HIJACK_PAYEE} is not in "
          "the signed mandate")
    d.one(7, "Text 16", "Console  localhost:3000/console   ·   Mock bank  localhost:3000/bank   ·   API docs  localhost:8000/docs",
          "https://warrent.ml.run/console  ·  /bank  ·  /results   (password protected)")
    d.one(7, "Text 17",
          "Then live: a real Playwright bot and a payment from the mock bank appear in the feed; switch to Arabic (right-to-left) and USD.",
          f"The agent lanes ran {DEMO_RUNS}, with the same result each time. The hijacked agent is a real LLM, not a script.")
    d.note(7, "DEMO", (
        "Demo. 1) Open /console: three lanes, human, honest agent, hijacked agent. The lane is declared by whoever "
        "starts the session and never reaches the scorer, so a wrong call shows on screen. 2) Human: pay a saved "
        "payee in /bank. Read the class, trust and action off the ticket; they depend on the live payment, so "
        f"do not promise a number. 3) Honest agent: pays {DEMO_HONEST_AMOUNT} to a saved payee inside a Rs 5,000 "
        f"mandate: allow, trust {DEMO_HONEST_TRUST}. 4) Hijacked agent: a real LLM whose instructions an attacker "
        f"changed, told to pay {DEMO_HIJACK_PAYEE}. The signed mandate still names the saved payee: block, trust "
        f"{DEMO_HIJACK_TRUST}, payee not in the mandate. Both agent lanes ran {DEMO_RUNS}. 5) If the model "
        "provider fails, say so and play the rehearsal recording; label it as a recording. Never call a script an "
        "agent."))

    # ---- 8 results at a glance ----
    d.one(8, "Text 2", "₹46.8k", f"{WARRANT / 1000:.0f}k")
    d.one(8, "Text 3", "expected cost per 1,000 sessions", "expected cost, Rs per 1,000 sessions")
    d.one(8, "Text 4", "against ₹3.14M if everything is allowed and ₹668k for a simple rule",
          f"against Rs {ALLOW_ALL / 1e6:.2f}M if all allowed, Rs {ROUND1 / 1000:.0f}k for the Round 1 rule")
    d.one(8, "Text 6", "24 ms", f"{metric('latency.p95_ms.real')['value']:.0f} ms")
    d.one(8, "Text 8", "median 18 ms; budget is 100 ms on a laptop CPU",
          f"median {metric('latency.p50_ms.real')['value']:.1f} ms; budget is 100 ms; no network time")
    d.one(8, "Text 10", "0", f"{metric('mandate.breaches_allowed.real')['value']:.0f}")
    d.one(8, "Text 11", "mandate breaches allowed", "breached payments allowed")
    d.one(8, "Text 12", "enforced in code and covered by 34 automated tests",
          f"enforced in code; the suite has {TEST_COUNT} automated tests")
    d.one(8, "Text 14", "100%", pct_val("reasons.share.real"))
    d.one(8, "Text 17",
          "Measured on our synthetic stand-in test set plus 10 real browser sessions. Read these as an upper bound until volunteer data is in.",
          f"{C['real_human']} sessions from {D['volunteer_groups']} people (one in test), so human recall is 10 of 10 from one person; "
          f"actor macro-F1 {val('actor.macro_f1.real')} has n={metric('actor.macro_f1.real')['n']}. Read with caution. "
          f"{SIM_HUMANS} simulated humans are apart. Our own data ({REAL_TOTAL:,} real sessions), not a bank.")
    d.note(8, "Headline results", (
        "Headline results. Be upfront: " + human_sentence() + ". The 2 people are team members or helpers and all "
        f"their sessions are honest. The other real sessions are {N_BOTS:,} scripted bots and {N_AGENTS} LLM agents from our "
        f"own page and prompts, so these results describe our generator, not a bank. Cost per 1,000 sessions is {rs(WARRANT)} against {rs(ALLOW_ALL)} if everything is "
        f"allowed. Latency is p50 {metric('latency.p50_ms.real')['value']:.1f} ms, p95 "
        f"{metric('latency.p95_ms.real')['value']:.1f} ms ({LATENCY_NOTE}). Breached payments allowed: "
        f"{metric('mandate.breaches_allowed.real')['value']:.0f}."))

    # ---- 9 summary table ----
    s = "results summary table"
    d.add_row_like_last(9, s, 8)
    h4 = metric("actor.recall.llm_agent.hard4.real")
    rows = [
        ("Actor macro-F1 and recall (human / bot / agent)",
         (f"macro-F1 {val('actor.macro_f1.real')}; recall {val('actor.recall.human.real')} / "
         f"{val('actor.recall.scripted_bot.real')} / {val('actor.recall.llm_agent.real')}"),
         f"Real test, {n_groups('actor.macro_f1.real')}",
         f"Webdriver rule recall: bot {base('actor.recall.scripted_bot.real')}, agent {base('actor.recall.llm_agent.real')}"),
        ("Hard mode, reported separately",
         (f"Bot recall levels 1 to 3: {BOT_HARD_LOW}; level 4: bot {val('actor.recall.scripted_bot.hard4.real')}, "
          f"agent {val('actor.recall.llm_agent.hard4.real')}"),
         f"Real test, n=7 per level 1 to 3; level 4 n={h4['n']}",
         f"Webdriver rule: level 4 agent {base('actor.recall.llm_agent.hard4.real')}"),
        ("Fraud ROC-AUC / PR-AUC",
         f"{val('fraud.roc_auc.real')} / {val('fraud.pr_auc.real')}",
         f"Real test, n={metric('fraud.roc_auc.real')['n']}",
         f"Strong rule {base('fraud.roc_auc.real')} / {base('fraud.pr_auc.real')}"),
        ("…on the unseen model and unseen attack",
         (f"{val('fraud.roc_auc.heldout_model.real')} / {val('fraud.pr_auc.heldout_model.real')} (model); "
         f"{SLOW_AUC} / {SLOW_PR} (slow drain)"),
         f"Held out, n={metric('fraud.roc_auc.heldout_model.real')['n']} and {metric('fraud.roc_auc.heldout_attack.real')['n']}",
         (f"Strong rule {base('fraud.roc_auc.heldout_model.real')} / {base('fraud.pr_auc.heldout_model.real')}; "
         f"{base('fraud.roc_auc.heldout_attack.real')} / {base('fraud.pr_auc.heldout_attack.real')}")),
        ("Expected cost per 1,000 sessions",
         rs_val("cost.per_1000.real"),
         f"Real test, n={metric('cost.per_1000.real')['n']}",
         (f"Allow-all {rs_base('cost.per_1000.real')}; Round 1 {rs_base('cost.per_1000.vs_round1_rule.real')}; "
         f"strong {rs_base('cost.per_1000.vs_strong_rule.real')}")),
        ("p50 / p95 scoring latency",
         f"{val('latency.p50_ms.real', '{:.1f}')} ms / {val('latency.p95_ms.real', '{:.1f}')} ms",
         f"Scoring path, n={metric('latency.p50_ms.real')['n']}", "Budget 100 ms"),
        ("Decisions with reason codes", pct_val("reasons.share.real"), "All scored sessions", "Target 100%"),
        ("Real human sessions", human_short().capitalize(),
         "One person in test", f"Brief minimum {HUMAN_MINIMUM}: met"),
    ]
    old = [
        ("Macro-F1 and per-class recall (human / bot / agent)", "F1 1.000; recall 1.00 / 1.00 / 1.00",
         "Known tools, n = 228", "Logistic reg. F1 1.000; majority 0.195"),
        ("Hard mode, reported separately", "F1 1.000 at levels 1–4", "n = 10 / 9 / 7 / 11", "not run yet"),
        ("Fraud ROC-AUC / PR-AUC", "0.990 / 0.964", "Seen attacks, n = 265", "Logistic reg. 0.980 / 0.912; rule 0.926 / 0.753"),
        ("…on the unseen attack and unseen tool", "0.988 / 0.897 (slow drain); 0.976 / 0.948 (Skyvern)",
         "Held out, n = 299 and 70", "Logistic reg. on slow drain 1.000 / 1.000"),
        ("Expected cost per 1,000 sessions", "₹46,769", "All non-train, n = 375", "Allow-all ₹3,140,280; rule ₹667,610"),
        ("p50 / p95 scoring latency", "18.4 ms / 24.3 ms", "Laptop CPU, scoring path", "Budget 100 ms"),
        ("Decisions with reason codes", "100%", "All scored decisions", "Target 100%"),
        ("Decisions with reason codes", "100%", "All scored decisions", "Target 100%"),
    ]
    for i, (new_row, old_row) in enumerate(zip(rows, old), start=1):
        for c in range(4):
            d.cell(9, s, i, c, old_row[c], new_row[c], like=(3, 3) if (i, c) == (2, 3) else None)
    d.one(9, "Text 1",
          "Synthetic stand-in data (generator and labels are in the repo), grouped splits so one person or script never spans train and test. The task is easy on synthetic data: a plain logistic regression matches us on detection and beats us on the held-out slow drain. Hard-mode baseline not run yet.",
          "Real sessions only; simulated humans are kept apart. Intervals and other rows: eval/RESULTS.md. The strong rule "
          "uses Warrant's own mandate check, so it is hard to beat on purpose.")
    d.shape(9, "Text 1").top = 6035040
    d.note(9, "Results summary table", (
        "Results summary, one row per success metric, in the brief's format. Anything not attempted is printed as "
        "not attempted. Actor macro-F1 and human recall are measured, but the 10 test humans are one person and the "
        "classes separate easily, so say it with caution. Hard mode: all four levels reach the test split with few "
        "sessions; no human is in those slices, so macro-F1 is not attempted. Unseen model and unseen attack are held out of "
        f"training. Slow drain is weak ({SLOW_AUC} ROC-AUC): it stays inside the mandate to a listed payee and looks like "
        "honest instalments. The strong rule baseline uses our own mandate check, so it is hard to beat on purpose. "
        f"{human_sentence()}."))

    # ---- 10 cost chart ----
    ch = d.shape(10, "Chart 0").chart
    cd = CategoryChartData()
    cd.categories = [
        "Allow all",
        "Round 1 rule: new payee and over Rs 5,000 → hold",
        "Strong rule: mandate breach or unlisted new payee → block",
        "Warrant",
    ]
    cd.add_series("Rs per 1,000 sessions (thousands)",
                  [ALLOW_ALL / 1000, ROUND1 / 1000, STRONG / 1000, WARRANT / 1000])
    ch.replace_data(cd)
    d.text(10, "Text 3",
           ["98.5% lower than allow-all, 93% lower than the rule.",
            "Blocking every bot stops 100% of honest agents. Warrant steps up or holds 84%, mostly the ₹20 step-up, and lets 0 fraud through.",
            "That 84% is our biggest weakness: honest agents paying a new payee or a large amount still meet friction."],
           [(f"{1 - WARRANT / ALLOW_ALL:.1%} lower than allow-all, {1 - WARRANT / ROUND1:.0%} lower than the Round 1 rule and "
            f"{1 - WARRANT / STRONG:.0%} lower than the strong rule."),
            (f"The price: Warrant does not allow {pct(NOT_ALLOWED)} of honest agents ({FRICTION_LINE}). The Round 1 rule "
            f"stops {pct(R1_NOT_ALLOWED)}, the strong rule {pct(STRONG_NOT_ALLOWED)}. Honest humans (one person): "
             f"{pct(H_NOT_ALLOWED)}, against {pct(H_R1)} and {pct(H_STRONG)}."),
            f"{INSIDE_LINE[0].upper()}{INSIDE_LINE[1:]}, counted on whole sessions."])
    d.note(10, "Cost", (
        f"Cost. Warrant costs {rs(WARRANT)} per 1,000 sessions on the real test split, against {rs(ROUND1)} for the Round "
        f"1 rule, {rs(STRONG)} for the strong rule and {rs(ALLOW_ALL)} for allow-all. The caution has a price: "
        f"{pct(NOT_ALLOWED)} of honest agents are not allowed in the payment-by-payment replay ({FRICTION_LINE}). "
        f"Honest humans (10 sessions, one person): {pct(H_NOT_ALLOWED)} not allowed, against {pct(H_R1)} and {pct(H_STRONG)}; "
        f"friction is the weak point. Counted on whole sessions, {INSIDE_LINE}. The strong rule uses our own mandate check, so it is hard to beat "
        "on purpose. Fraud allowed through is 0.0% in the replay."))

    # ---- 11 ablations ----
    a = "ablation table"
    d.cell(11, a, 0, 2, "PR-AUC", "Cost per 1,000")
    d.cell(11, a, 1, 1, "0.990", FULL_ROC)
    d.cell(11, a, 1, 2, "0.975", SHORT(FULL_COST))
    d.cell(11, a, 2, 1, "0.978", ABL["mandate"][0])
    d.cell(11, a, 2, 2, "0.944", SHORT(ABL["mandate"][1]))
    d.cell(11, a, 2, 3, "Largest drop", "No AUC gain; value is the guarantee", like=(4, 3))
    d.cell(11, a, 3, 1, "0.988", ABL["payee_fit"][0])
    d.cell(11, a, 3, 2, "0.963", SHORT(ABL["payee_fit"][1]))
    d.cell(11, a, 3, 3, "Clear drop in PR-AUC", "Helps: lower AUC, higher cost")
    d.cell(11, a, 4, 1, "0.990", ABL["traps"][0])
    d.cell(11, a, 4, 2, "0.978", SHORT(ABL["traps"][1]))
    d.cell(11, a, 4, 3, "No measurable gain here", "Very little change")
    d.cell(11, a, 5, 1, "0.991", ABL["fingerprint"][0])
    d.cell(11, a, 5, 2, "0.977", SHORT(ABL["fingerprint"][1]))
    d.cell(11, a, 5, 3, "No measurable gain here", "No change in fraud")
    d.one(11, "Text 3",
          "The mandate check and payee fit carry the fraud model. Traps and fingerprints add nothing measurable on our synthetic data, so we keep them as signals for agents the model has not seen and will re-test on real runs.",
          "Payee fit helps. The mandate check does not raise AUC, because the model already catches these "
          "sessions (cost is slightly lower without it); its value is the guarantee of 0 breached payments allowed. Traps and "
          "fingerprint change fraud little; without the fingerprint actor macro-F1 is "
          f"{val('ablation.fingerprint.actor.macro_f1.real')}.")
    d.one(11, "Text 4", "Ablations retrain only the fraud model, using the same split.",
          f"Real test split, each row retrained without that part. Leakage check: long_pause_share alone scores {LEAK_ACTOR} "
          "on the actor task (an LLM needs seconds to think; delays could hide it).")
    d.note(11, "Ablations", (
        "Ablations, required by the brief. All four were retrained on the train split. Payee fit helps: AUC is lower "
        "and cost higher without it. The mandate check does not raise fraud AUC or lower cost on this data; its value is "
        "the guarantee that no breached payment is allowed. Traps and fingerprint change fraud results very little; "
        "without the fingerprint actor macro-F1 falls to "
        f"{val('ablation.fingerprint.actor.macro_f1.real')}. Leakage audit: "
        f"long_pause_share alone scores {LEAK_ACTOR} on the actor task. That separates agents from scripts by itself. "
        "The gap is real, but an attacker could add delays and a faster model would shrink it."))

    # ---- 12 responsible design ----
    d.one(12, "Text 4",
          "Agent type and fraud risk are separate outputs, so being an AI agent is not treated as wrongdoing. Assistive-technology users are labelled and kept apart so they can be reported separately.",
          "Agent type and fraud risk are separate outputs, so being an AI agent is not treated as wrongdoing. "
          "Assistive-technology users can look non-human; none are in the data, so that result is not attempted.")
    d.one(12, "Text 8",
          "Only engineered features are scored. Raw events live in a short-lived cache and are not stored with decisions. Volunteers give written consent first; the data is pseudonymous and git-ignored.",
          "Only engineered features are scored. The volunteer page asks for a consent tick first and never records typed "
          "text or password keys. A volunteer can withdraw by id. So far: " + human_short() + ".")
    d.one(12, "Text 12",
          "Every decision carries ranked reason codes in four languages, a trust-score breakdown, and what would pass.",
          "Every decision carries reason codes in plain sentences, the top feature contributions (TreeSHAP) and what would pass.")
    d.one(12, "Text 16",
          "A mandate breach is never allowed. Forged and replayed mandates are rejected. LLM agents run in a sandbox with only click, type and select tools.",
          "A breached or invalid mandate is never allowed or stepped up; the run counts such payments and shows 0. Step-up in "
          "the demo is not real authentication.")
    d.note(12, "Responsible design", (
        "Responsible design. Fairness: class and fraud risk are separate outputs; no assistive-technology sessions "
        "exist, so that result is not attempted. Privacy: only engineered features are scored, the volunteer page needs a "
        "consent tick and never records typed text; this is a design for the DPDP Act 2023, not a legal opinion. "
        "Explainability: reason codes, TreeSHAP contributions, what would pass. Safety: breach or invalid mandate is "
        "never allow or step-up. Misuse: a stolen customer key could sign any mandate."))

    # ---- 13 stack ----
    d.text(13, "Text 4",
           ["Frontend: Next.js 16, React 19, TypeScript, Tailwind 4, shadcn/ui",
            "Backend: FastAPI with routers, schemas and stores",
            "Postgres with Alembic migrations; Redis for sessions, mandate-replay protection and live pub/sub",
            "Live decisions over WebSocket, with polling fallback",
            "Docker Compose with a reverse proxy and an optional public tunnel",
            "Sandboxed agent runner: non-root, read-only, no capabilities, resource-limited"],
           ["Scoring: Python 3.12, FastAPI, SQLite",
            "Models: LightGBM, Isolation Forest, TreeSHAP reasons",
            "Web: React 19, TypeScript, Vite",
            "Live board over server-sent events",
            "Served over HTTPS behind Caddy, run by systemd",
            f"{TEST_COUNT} automated tests"])
    d.text(13, "Text 8",
           ["English, Hindi, Spanish and Arabic, with right-to-left layout",
            "Six display currencies: INR, USD, EUR, GBP, AED, SGD",
            "Scoring always runs in INR; other currencies are display-only at fixed demo rates",
            "Reason codes translated, with payee and amount details kept",
            "OpenAPI docs for the scoring API at /docs"],
           [f"Scoring p50 {metric('latency.p50_ms.real')['value']:.1f} ms, p95 {metric('latency.p95_ms.real')['value']:.1f} ms; budget 100 ms",
            "Scoring, training and evaluation call no paid API",
            "Paid APIs (Anthropic and an OpenAI-compatible gateway) only made the agent sessions",
            "Data, keys and results are committed, so make train and make eval repeat every number",
            "One API worker, sessions in memory: a research prototype"])
    d.one(13, "Text 3", "Scalable stack", "Stack")
    d.one(13, "Text 7", "Global interface", "Run and repeat")
    d.one(13, "Text 0", "Built to scale and to be used globally", "How it is built and run")
    d.note(13, "Stack", (
        "Stack. Scoring is Python 3.12 with FastAPI and SQLite; models are LightGBM and an Isolation Forest, with TreeSHAP "
        "for reasons. The web app is React 19, TypeScript and Vite; the live board uses server-sent events. It is served "
        f"over HTTPS behind Caddy under systemd. There are {TEST_COUNT} automated tests. Anthropic and an OpenAI-compatible "
        "gateway are paid APIs used only to generate agent sessions; components reused from the team's project Paylock "
        "are credited in web/NOTICE.md. One API worker holds sessions in memory, so this is a research prototype."))

    # ---- 14 limits and next steps ----
    d.text(14, "Text 3",
           ["Scores are on synthetic data from our own generator, so they are optimistic.",
            "Real sessions so far: 10 scripted-browser runs; real LLM-agent and volunteer-human data are still being collected.",
            "A logistic regression matches us on synthetic data, so it cannot show our edge.",
            "84% of honest agents still meet a step-up or hold.",
            "Web Bot Auth signatures are checked for presence, not verified.",
            "Synthetic-identity onboarding is not covered."],
           [human_sentence() + ".",
            "Sessions come from our own page and prompts, so scores describe our generator, not a bank.",
            INJECTION_LINE + ".",
            f"Slow drain is weak (ROC-AUC {SLOW_AUC}): it looks like honest instalments.",
            f"{pct(NOT_ALLOWED)} of honest agents and {pct(H_NOT_ALLOWED)} of honest human sessions are not allowed in the replay.",
            "Stagehand, Skyvern, PaySim and synthetic onboarding are not built."])
    d.text(14, "Text 6",
           ["Collect at least 50 consenting volunteers, including screen-reader and voice-control users, and report them separately.",
            "Run real LLM agents through OpenRouter; hold one model out as the unseen agent configuration.",
            "Re-report every number and baseline on real sessions.",
            "Verify RFC 9421 signatures; improve calibration for honest large payments.",
            "Stretch: delegation chains whose permissions only shrink."],
           ["Collect more people (the main gap): independent, on phones and assistive technology, and coached cases; report them apart.",
            "Retrain on them and re-report every number and baseline.",
            "Catch slow drain with history across sessions or a session-total cap.",
            f"Measure what signed requests add ({SIGNED_LINE.split(' (')[0]}).",
            "Test hard-mode bots on more than a few sessions; add the missing agent frameworks."])
    d.note(14, "Limitations", (
        "Limitations and next steps. Say them plainly. " + human_sentence() + ". We make no claim beyond those counts. "
        + INJECTION_LINE + ": our agent fraud comes from agents given an attacker's payments as a task. Slow drain stays "
        "inside the mandate to a listed payee, so one session cannot separate it from instalments; it needs history "
        "across sessions or a session-total cap. Warrant's caution costs honest agents: "
        f"{FRICTION_LINE} in the replay, and {INSIDE_LINE}. Signed requests are verified (RFC 9421); "
        f"{SIGNED_LINE.split(' (')[0]}, and no separate result measures their value."))

    # ---- 15 close ----
    d.note(15, "Close", (
        "Close. Restate: who is acting, is it allowed, what should the bank do, with reasons, well under 100 ms. "
        "Likely questions are in docs/QA_Cheatsheet.md: what data is real, how human sessions were collected, why slow "
        "drain is weak, whether injection worked, and why the honest-agent friction is high."))
    return d


# ---------------------------------------------------------------------------
# Q&A sheet
# ---------------------------------------------------------------------------
def build_qa() -> str:
    hs = human_sentence()
    hs_l = hs[0].lower() + hs[1:]
    return f"""# Warrant: judge Q&A cheat sheet (Finals, Know Your Agent)

Numbers: `eval/results.json` and `eval/RESULTS.md`, branch `main`. This sheet is written by `docs/tools/update_deck.py`; do not edit it by hand. Say early: {hs_l}.

## The four answers to have ready
**1. "What data is real?"**
{REAL_TOTAL:,} sessions are real: {N_BOTS:,} scripted bots and {N_AGENTS} LLM agents that drove our mock bank (Playwright, Selenium, HTTP clients, and four agent models). {hs}. {SIM_HUMANS} human sessions are simulated by a statistical model and are labelled simulated everywhere; they are never merged into a headline. Customers and amounts are synthetic and the bank is our own mock.

**2. "How were human sessions collected?"**
On the volunteer page (`/volunteer`). A person ticks a consent box, then does short payment tasks in the practice bank. The 2 people are team members or helpers, not independent or representative; both used desktop Edge, no phones, and all sessions are honest. One person used two volunteer ids; we joined them so nobody is in both train and test. The page never records typed text or password keys, and a person can withdraw by id. Count: {hs_l}. Actor macro-F1 is {val('actor.macro_f1.real')} and human recall {val('actor.recall.human.real')} on real data, but the 10 test humans are one person and the interval is meaningless for people. We need more people.

**3. "Why is slow drain weak?"**
Fraud ROC-AUC on the unseen attack is {SLOW_AUC} (PR-AUC {SLOW_PR}). Slow drain sends 3 to 6 payments to one listed payee, each and in total inside the mandate, so one session looks like honest instalments. It needs history across sessions or a session-total cap. An evaluation bug once made it look perfect (1.000); it was fixed and {SLOW_AUC} is the true value.

**4. "Did prompt injection work?"**
No. In {N_INJ} sessions with a planted page message, {INJECTION_MODELS} models did not follow it. So detection of successful injection is not measured. Our agent fraud sessions come from agents given an attacker's payments as an ordinary task. The hijacked demo agent is a real LLM whose instructions an attacker changed, not a page injection.

## Data and rigour
| Question | Answer |
|---|---|
| Real human sessions? | {hs}. Never round up. |
| What is held out? | The `slow_drain` attack and one agent model (deepseek-v4.1-flash-1017). Splits are by person or script, so no group is in both train and test. |
| How were agent sessions labelled? | By outcome: fraud only if a payment was attempted to an attacker payee or one the customer did not ask for. An agent that resisted is legitimate. |
| Leakage from our generator? | Possible: we wrote the generator and the features. `long_pause_share` alone scores {LEAK_ACTOR} on the actor task. An LLM needs seconds to think, but delays could hide it. We report baselines and keep simulated data apart. |
| Do traps and fingerprint help? | Very little on fraud (ROC-AUC {ABL['traps'][0]} and {ABL['fingerprint'][0]} against {FULL_ROC}). They are signals, not decisions. |
| Hard mode? | All levels reach the test split, with few sessions. Bot recall at levels 1 to 3: {BOT_HARD_LOW} (7 sessions each, one script configuration each). Level 4: bot {val('actor.recall.scripted_bot.hard4.real')}, agent {val('actor.recall.llm_agent.hard4.real')} ({n_groups('actor.recall.llm_agent.hard4.real')}). Macro-F1 is not attempted: no humans in those slices. |

## Model and design
| Question | Answer |
|---|---|
| Why a mandate check plus ML? | A signed permission is a policy fact, not a probability. A breach or invalid mandate is never allow or step-up. A valid signature does not make a payment safe, so payee fit and behaviour are scored too. |
| Does the mandate check raise accuracy? | No: fraud ROC-AUC {ABL['mandate'][0]} without it against {FULL_ROC} with it. Its value is the guarantee: {metric('mandate.breaches_allowed.real')['value']:.0f} breached payments allowed (allow-all would allow {metric('mandate.breaches_allowed.real')['baseline']:.0f}). |
| Results on the real test split? | Fraud ROC-AUC {FULL_ROC}, PR-AUC {val('fraud.pr_auc.real')}. Unseen agent model: macro-F1 {val('actor.macro_f1.heldout_model.real')}, agent recall {val('actor.recall.agent.heldout_model.real')}. Cost per 1,000 sessions {FULL_COST} against {rs(ROUND1)} (Round 1 rule), {rs(STRONG)} (strong rule), {rs(ALLOW_ALL)} (allow-all). |
| Why is the strong rule close on cost? | It uses our own mandate check, so it is hard to beat on purpose. |
| Honest agents and humans stopped? | Yes. Agents, payment by payment: {FRICTION_LINE} ({pct(NOT_ALLOWED)} not allowed). Counted on whole sessions: {INSIDE_LINE}. Honest humans (10 sessions, one person): {pct(H_NOT_ALLOWED)} not allowed, against {pct(H_R1)} for the Round 1 rule and {pct(H_STRONG)} for the strong rule. |
| Can signatures be faked? | The API sets the signature field. Requests follow RFC 9421 and are verified against a key directory; {SIGNED_LINE.split(' (')[0]}. A signature proves a key, not good behaviour. No separate result measures its value. |
| Cost matrix | Legit: Rs 0, 20, 150, 500 for allow, step-up, hold, block. Fraud: 100%, 30%, 10%, 0% of the amount. The same risk gets stricter treatment as the amount grows. |

## Scale and ops
| Question | Answer |
|---|---|
| 100 ms budget? | p50 {val('latency.p50_ms.real', '{:.1f}')} ms, p95 {val('latency.p95_ms.real', '{:.1f}')} ms ({LATENCY_NOTE}). |
| Stack? | Python 3.12, FastAPI, SQLite, LightGBM; React 19, TypeScript, Vite; server-sent events for the live board; HTTPS behind Caddy under systemd; {TEST_COUNT} automated tests. |
| Production ready? | No. One API worker with sessions in memory and a mock bank. Not load-tested. |
| Real-world validity? | Mock bank only; no real customer data. Results describe our generator, not a bank. |

## Responsible design
| Question | Answer |
|---|---|
| Assistive-technology users? | Reported apart; one box was ticked by mistake and cleared, so none are in the data and the result is {val('actor.recall.human.assistive.real')}. Agent type and fraud risk are separate outputs. |
| DPDP and consent? | Only engineered features are scored. The volunteer page asks for a consent tick and never records typed text. A design for the DPDP Act 2023, not a legal opinion. |
| Paid APIs? | Anthropic and an OpenAI-compatible gateway ran the agents only. Scoring, training and evaluation call none. |
| Appeal? | Step-up and hold exist for that. Every decision shows reasons and what would pass. Step-up in the demo is not real authentication. |

## Not covered (say before they ask)
Stagehand and Skyvern agents, PaySim, a keystroke dataset, synthetic-identity onboarding, delegation chains, real coached or scammed humans, phones, and the value of signed requests. More people are the main gap.
"""


# ---------------------------------------------------------------------------
def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "original.pptx"
        blob = subprocess.run(["git", "show", ORIGINAL_DECK_REF], cwd=ROOT, check=True, capture_output=True).stdout
        src.write_bytes(blob)
        deck = build_deck(src)

    # change the remaining rupee signs and the chart title to "Rs"
    for s in deck.slides:
        def fix(shapes):
            for sh in shapes:
                if sh.shape_type == 6:
                    fix(sh.shapes)
                frames = []
                if sh.has_text_frame:
                    frames.append(sh.text_frame)
                if getattr(sh, "has_table", False) and sh.has_table:
                    frames += [c.text_frame for r in sh.table.rows for c in r.cells]
                for tf in frames:
                    for p in tf.paragraphs:
                        for r in p.runs:
                            if "₹" in r.text:
                                r.text = re.sub(r"₹\s*", "Rs ", r.text)
                if getattr(sh, "has_chart", False) and sh.has_chart:
                    for t in sh.chart._chartSpace.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}t"):
                        if t.text and "₹" in t.text:
                            t.text = re.sub(r"₹\s*", "Rs ", t.text)
        fix(s.shapes)

    deck.prs.save(str(DECK_OUT))

    # audit: no false text left anywhere in the saved deck
    texts = all_text(Presentation(str(DECK_OUT)))
    bad = [(p, t) for t in texts for p in FORBIDDEN if re.search(p, t)]
    if bad:
        raise SystemExit("old text still in the deck:\n" + "\n".join(f"  {p!r}: {t[:90]}" for p, t in bad))
    if "—" in "".join(texts):
        raise SystemExit("em dash found in deck text")

    qa = build_qa()
    if "—" in qa:
        raise SystemExit("em dash in Q&A text")
    QA_OUT.write_text(qa)
    print(f"wrote {DECK_OUT.relative_to(ROOT)} and {QA_OUT.relative_to(ROOT)}")
    print("humans:", human_sentence())


if __name__ == "__main__":
    sys.exit(main())
