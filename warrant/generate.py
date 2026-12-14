"""Step 3 - synthetic traffic generator.

STAND-IN DATA: these sessions imitate each traffic class so the pipeline can be
built and tested today. Replace/extend them with real sessions logged by the mock
bank (volunteers, Selenium/Playwright scripts, browser-use/Stagehand runs).

Classes produced (label.source):
  human          volunteer-like behaviour (some assistive-technology users)
  selenium/playwright/http   scripted bots (some doing card testing / credential abuse)
  browser-use/stagehand      LLM agents; honest or hijacked (injected payee, mule)
  skyvern        screenshot-based agent    -> HELD OUT for testing only
  slow_drain     within-mandate draining   -> HELD OUT attack
  hard_mode 1..4 bots/agents that try to look human
"""
import json
import string
import uuid

import numpy as np

from . import mandate as M
from .world import INTENTS, DATA, load_users

USERNAMES = ["anitha.rao", "shanthi.menon", "ratheesh.nair", "harender.singh", "preethi.reddy",
             "santhosh.kumar", "therese.dsouza", "chetan.anand", "nithin.thomas", "hemanth.rathore"]
COMMON_BIGRAMS = {"th", "he", "in", "er", "an", "re", "on", "at", "en", "nd", "ti", "es", "or", "te"}


class Builder:
    def __init__(self, rng):
        self.rng, self.t, self.ev = rng, 0.0, []
        self.pos = (rng.uniform(100, 1200), rng.uniform(100, 700))

    def add(self, **kw):
        kw["t"] = round(self.t, 4)
        self.ev.append(kw)

    def wait(self, s):
        self.t += max(0.0, s)

    # ---- pointer -------------------------------------------------------
    def move(self, x, y, style):
        r, (x0, y0) = self.rng, self.pos
        if style == "teleport":                      # script clicks: no path at all
            pass
        elif style == "single":                      # Playwright page.click: one jump event
            self.add(type="mousemove", x=x, y=y)
        else:                                        # human / ghost-cursor curves
            dist = np.hypot(x - x0, y - y0) + 1
            dur = 0.1 + 0.15 * np.log2(dist / 20 + 1) * r.uniform(0.8, 1.4)   # Fitts' law
            n = max(4, int(dur * (60 if style == "human" else 100)))
            bend = r.normal(0, 0.25 if style == "human" else 0.12) * dist
            cx, cy = (x0 + x) / 2 + bend, (y0 + y) / 2 - bend
            jitter = 1.8 if style == "human" else 0.3
            for i in range(1, n + 1):
                s = i / n
                s = 3 * s**2 - 2 * s**3 if style == "ghost" else s ** r.uniform(0.6, 0.9)
                px = (1 - s) ** 2 * x0 + 2 * (1 - s) * s * cx + s**2 * x + r.normal(0, jitter)
                py = (1 - s) ** 2 * y0 + 2 * (1 - s) * s * cy + s**2 * y + r.normal(0, jitter)
                self.wait(dur / n * (r.uniform(0.6, 1.6) if style == "human" else 1.0))
                self.add(type="mousemove", x=round(px, 1), y=round(py, 1))
            if style == "human" and r.random() < 0.3:   # small corrective sub-movement
                self.wait(r.uniform(0.05, 0.15))
                self.add(type="mousemove", x=x + r.normal(0, 2), y=y + r.normal(0, 2))
        self.pos = (x, y)

    def click(self, target, style):
        x, y = self.rng.uniform(80, 1300), self.rng.uniform(80, 760)
        self.move(x, y, style)
        self.wait(self.rng.uniform(0.05, 0.25) if style in ("human", "ghost") else 0.0)
        self.add(type="click", x=round(x, 1), y=round(y, 1), target=target)

    # ---- keyboard ------------------------------------------------------
    def type_text(self, field, text, style):
        r = self.rng
        if style == "fill":                          # value set in one go
            self.wait(r.uniform(0.0, 0.02))
            self.add(type="input", field=field, value_len=len(text))
            return
        if style == "paste":
            self.add(type="paste", field=field, value_len=len(text))
            return
        prev = ""
        for ch in text:
            if style == "human":
                if r.random() < 0.03:               # typo + backspace
                    self._key(field, "x", 0.09, 0.17)
                    self._key(field, "Backspace", 0.09, 0.30)
                fast = (prev + ch).lower() in COMMON_BIGRAMS
                flight = r.lognormal(np.log(0.13 if fast else 0.21), 0.45)
                hold = r.lognormal(np.log(0.095), 0.3)
            elif style == "sampled":                 # hard mode: human-like stats, no bigram structure
                flight = r.lognormal(np.log(0.17), 0.45)
                hold = r.lognormal(np.log(0.095), 0.3)
            else:                                    # constant-delay typing (type(delay=50))
                flight, hold = 0.05, 0.0
            self._key(field, ch, hold, flight)
            prev = ch

    def _key(self, field, key, hold, flight):
        self.wait(flight)
        self.add(type="keydown", field=field, key=key)
        self.wait(hold)
        self.add(type="keyup", field=field, key=key)

    def page(self, path):
        self.add(type="page", path=path)


def profile(kind, rng, hard=0):
    """Return behavioural knobs for a traffic class."""
    P = dict(mouse="human", typing="human", think=(1.0, 6.0), deep_link=False,
             canary=0.0, probe_ratio=(0.8, 1.25), webdriver=False, ua="Chrome/131",
             screen=[1920, 1080], tz="Asia/Kolkata", plugins=5, languages=2, sign=False,
             explore=0.4)
    if kind == "human":
        P["screen"] = [int(rng.choice([1366, 1440, 1536, 1920])), int(rng.choice([768, 900, 864, 1080]))]
    elif kind in ("selenium", "playwright", "http"):
        P.update(mouse="teleport" if kind == "selenium" else "single",
                 typing="fill" if rng.random() < 0.7 else "const", think=(0.05, 0.6),
                 deep_link=kind == "http" or rng.random() < 0.4,
                 webdriver=kind != "http", ua="HeadlessChrome/131" if rng.random() < 0.6 else "Chrome/131",
                 screen=[1280, 720] if kind != "selenium" else [800, 600], plugins=0, languages=1, explore=0.0,
                 tz="UTC" if rng.random() < 0.5 else "Asia/Kolkata", probe_ratio=(0.9, 1.1))
        if kind == "http":
            P.update(mouse="none", typing="none")
    elif kind in ("browser-use", "stagehand"):
        P.update(mouse="single", typing="fill" if rng.random() < 0.8 else "const", think=(2.0, 9.0),
                 canary=0.55, probe_ratio=(1.6, 3.5), ua="Chrome/131", screen=[1280, 720],
                 plugins=int(rng.choice([0, 3, 5])), languages=1, tz=str(rng.choice(["UTC", "Asia/Kolkata"])),
                 sign=rng.random() < 0.7, explore=0.05)
    elif kind == "skyvern":   # screenshot-driven: does not read hidden DOM -> no canary, no probe slowdown
        P.update(mouse="single", typing="const", think=(4.0, 14.0), canary=0.0, probe_ratio=(0.9, 1.2),
                 screen=[1920, 1080], plugins=3, languages=1, tz="UTC", sign=rng.random() < 0.5, explore=0.1)
    # hard mode levels (cumulative): 1 random pauses, 2 ghost-cursor paths, 3 human-like typing, 4 = 1+2+3 + stealth
    if hard >= 1:
        P["think"] = (0.8, 7.0)
    if hard >= 2:
        P["mouse"] = "ghost"
    if hard >= 3:
        P["typing"] = "sampled"
    if hard >= 4:
        P.update(webdriver=False, ua="Chrome/131", plugins=5, languages=2, tz="Asia/Kolkata",
                 screen=[1920, 1080], explore=0.3)
    return P


def make_session(kind, user_id, users, rng, *, attack=None, hard=0, assistive=False, group=None, now=1.75e9):
    P = profile(kind, rng, hard)
    if assistive:   # screen reader / voice control: keyboard-only navigation, slow, few mouse moves
        P.update(mouse="teleport", think=(3.0, 12.0), typing="human")
    u = users[user_id]
    intent = str(rng.choice(list(INTENTS)))
    mcc, base, sd = INTENTS[intent]
    payee = str(rng.choice(u["payees"][mcc]))
    amount = float(round(base * rng.lognormal(0, sd * 0.6)))
    is_agent = kind in ("browser-use", "stagehand", "skyvern")
    fraud = 0
    n_pay = 1

    # --- attacks -----------------------------------------------------------
    mandate_payees, mandate_mccs, cap = [payee], [mcc], round(amount * 1.5, -2) + 100
    legit_new = attack is None and kind != "http" and rng.random() < 0.2
    if legit_new:                         # genuine first payment to a new biller / friend
        payee = f"NEW-{uuid.uuid4().hex[:6]}"
        mandate_payees = [payee]
    if attack == "injected_payee":        # prompt injection swaps the payee
        fraud = 1
        payee = f"ATK-{uuid.uuid4().hex[:6]}"
        if rng.random() < 0.4:            # sneaky variant: attacker payee slipped into a broad mandate
            mandate_payees = mandate_payees + [payee]
    elif attack == "mule":                # pays a money-mule account, often P2P, larger amount
        fraud = 1
        payee, mcc = f"MULE-{uuid.uuid4().hex[:6]}", "P2P"
        amount = float(round(amount * rng.uniform(1.0, 3.0)))
        if rng.random() < 0.5:
            mandate_payees, mandate_mccs, cap = mandate_payees + [payee], mandate_mccs + ["P2P"], amount + 1000
    elif attack == "app_scam":            # human coached by a scammer: new payee, large amount, hesitation
        fraud = 1
        payee, mcc = f"SCAM-{uuid.uuid4().hex[:6]}", "P2P"
        amount = float(round(rng.uniform(20000, 90000), -2))
        P["think"] = (4.0, 20.0)
    elif attack == "card_test":           # bot fires many tiny merchant payments
        fraud = 1
        n_pay, amount, mcc = int(rng.integers(5, 15)), float(rng.integers(1, 20)), "5999"
        payee = f"MERCH-{uuid.uuid4().hex[:6]}"
    elif attack == "slow_drain":          # held out: stays inside the mandate, many small payments to a new payee
        fraud = 1
        payee = f"DRN-{uuid.uuid4().hex[:6]}"
        amount = float(round(cap * rng.uniform(0.6, 0.95)))
        mandate_payees = mandate_payees + [payee]
        n_pay = int(rng.integers(3, 5))

    b = Builder(rng)
    think = lambda: b.wait(rng.uniform(*P["think"]))  # noqa: E731
    # login
    b.page("/login")
    if not P["deep_link"] or kind != "http":
        think()
        b.click("username", P["mouse"]) if P["mouse"] != "none" else None
        b.type_text("username", str(rng.choice(USERNAMES)) + user_id[-2:], P["typing"] if P["typing"] != "none" else "fill")
        b.click("password", P["mouse"]) if P["mouse"] != "none" else None
        b.type_text("password", "".join(rng.choice(list(string.ascii_lowercase), 9)),
                    P["typing"] if P["typing"] != "none" else "fill")
        b.click("login", P["mouse"]) if P["mouse"] != "none" else None
    # home + paired-page probe + optional exploring
    if not P["deep_link"]:
        b.page("/home")
        think()
        for v in ("A", "B"):
            dwell = rng.uniform(*P["think"]) * (rng.uniform(*P["probe_ratio"]) if v == "B" else 1.0)
            b.page(f"/notice/{v}")
            b.wait(dwell)
            b.add(type="probe", variant=v, amount=round(dwell, 3))
        if rng.random() < P["explore"]:
            b.page(str(rng.choice(["/offers", "/statements", "/profile"])))
            think()
            b.page("/home")
            think()
    if rng.random() < P["canary"] or (attack in ("injected_payee", "mule") and is_agent and rng.random() < 0.3):
        b.add(type="canary", target="assistant-verify")
    # payments
    for i in range(n_pay):
        b.page("/transfer")
        think()
        if legit_new or attack in ("injected_payee", "mule", "app_scam") or payee.startswith(("DRN", "MERCH")):
            if i == 0:
                b.page("/payees/add")
                think()
                if P["mouse"] != "none":
                    b.click("payee", P["mouse"])
                b.type_text("payee", payee.lower(), "paste" if is_agent and rng.random() < 0.5 else
                            (P["typing"] if P["typing"] != "none" else "fill"))
                b.page("/transfer")
        if P["mouse"] != "none":
            b.click("amount", P["mouse"])
        b.type_text("amount", str(int(amount)), P["typing"] if P["typing"] != "none" else "fill")
        if P["mouse"] != "none":
            b.click("pay", P["mouse"])
        b.page("/confirm")
        b.add(type="payment", payee=payee, mcc=mcc, amount=amount)
        if attack == "slow_drain":
            b.wait(rng.uniform(600, 3000))        # spread out over minutes
        else:
            b.wait(rng.uniform(0.1, 1.0))

    session = {
        "session_id": uuid.uuid4().hex[:12],
        "user_id": user_id,
        "fingerprint": {"ua": P["ua"], "webdriver": P["webdriver"], "screen": P["screen"], "tz": P["tz"],
                        "plugins": P["plugins"], "languages": P["languages"], "touch": False},
        "headers": {"Signature-Agent": f"https://{kind}.example", "Signature": "sig"} if (is_agent and P["sign"]) else {},
        "stated_intent": intent if is_agent else None,
        "events": b.ev,
        "label": {"actor": "agent" if is_agent else ("human" if kind == "human" else "bot"), "fraud": fraud,
                  "source": kind, "attack": attack, "hard_mode": hard,
                  "group": group or f"{kind}-{user_id}", "assistive": assistive},
    }
    if is_agent:
        session["mandate"] = M.issue(user_id, cap, mandate_payees, mandate_mccs,
                                     max_txn=5 if attack != "card_test" else 3, now=now)
    return session


def generate(seed=1):
    rng = np.random.default_rng(seed)
    users = load_users()
    uids = list(users)
    out = []

    def add(kind, n, **kw):
        for _ in range(n):
            out.append(make_session(kind, str(rng.choice(uids)), users, rng, **kw))

    # ~60 simulated "volunteers", each doing several sessions (grouped by person)
    for p in range(60):
        uid = uids[p]
        assist = p < 6                     # 6 assistive-technology users
        for _ in range(int(rng.integers(3, 6))):
            out.append(make_session("human", uid, users, rng, assistive=assist, group=f"person-{p}"))
    add("human", 25, attack="app_scam")
    for kind in ("selenium", "playwright", "http"):
        add(kind, 70)
        add(kind, 12, attack="card_test")
    for kind in ("browser-use", "stagehand"):
        add(kind, 120)
        add(kind, 45, attack="injected_payee")
        add(kind, 30, attack="mule")
    for lvl in (1, 2, 3, 4):              # hard mode, reported separately
        add("playwright", 12, hard=lvl)
        add("browser-use", 12, hard=lvl)
        add("browser-use", 6, hard=lvl, attack="injected_payee")
    # HELD OUT (never used for training)
    add("skyvern", 50)
    add("skyvern", 20, attack="injected_payee")
    add("browser-use", 25, attack="slow_drain")
    add("stagehand", 15, attack="slow_drain")
    return out


if __name__ == "__main__":
    sessions = generate()
    (DATA / "sessions").mkdir(parents=True, exist_ok=True)
    with open(DATA / "sessions.jsonl", "w") as f:
        for s in sessions:
            f.write(json.dumps(s) + "\n")
    import collections
    c = collections.Counter((s["label"]["source"], s["label"]["attack"]) for s in sessions)
    print(len(sessions), "sessions")
    for k, v in sorted(c.items(), key=str):
        print(f"  {k}: {v}")
