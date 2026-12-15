"""Simulated human sessions. A SUPPLEMENT, never counted as volunteers or as real data.

Every record gets origin='simulated' and source='simulated'. The events are generated from a small model of
human behaviour (lognormal key dwell and flight times, curved mouse paths with Fitts-like timing, thinking
pauses, typos, some paste, keyboard-only users). They are not what the bank logger saw, and build.py reports
them separately so that no headline number mixes them with real sessions.

  python -m traffic.simulate --n 300 --seed 3

It simulates people only: coached APP-scam victims (fraud, human) and ordinary customers (legitimate). It never
produces scripted bot or LLM agent sessions, because nothing here could have chosen those actions for real.
"""
from __future__ import annotations

import argparse
import math
import random
from dataclasses import dataclass
from pathlib import Path

from warrant.contract import Profile

from .bots import bezier_path
from .common import (
    TIMEZONES,
    UAS,
    VAR_DIR,
    VIEWPORTS,
    Plan,
    fmt_amount,
    jsonl_append,
    make_label,
    make_record,
    read_jsonl,
)
from .typologies import build_plan

COMMON = {"th", "he", "in", "er", "an", "re", "on", "at", "en", "nd", "ti", "es", "or", "te"}  # as the web logger
SHIFTED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ!@#$%^&*()_+")
MOBILE_UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) "
             "Chrome/{v}.0.0.0 Mobile Safari/537.36")


@dataclass
class Persona:
    pid: str
    dwell: float  # mean key hold, seconds
    flight: float  # mean gap between key presses
    think: float  # mean thinking pause
    mouse: float  # speed factor
    kind: str  # mouse | touch | keyboard
    paste_rate: float
    autofill: float  # password manager fills the login fields
    enter_submit: float  # presses Enter instead of clicking the button
    screen: tuple[int, int]
    chrome_h: int
    tz: str
    ua: str
    languages: int

    @property
    def keyboard_only(self) -> bool:
        return self.kind == "keyboard"


def make_persona(rng: random.Random, k: int) -> Persona:
    kind = rng.choices(["mouse", "touch", "keyboard"], [84, 10, 6])[0]
    scr = rng.choice(VIEWPORTS[4:5] if kind == "touch" else VIEWPORTS[:4] + VIEWPORTS[5:])
    v = rng.choice([129, 130, 131])
    ua = MOBILE_UA.format(v=v) if kind == "touch" else rng.choice(UAS).format(v=v)
    return Persona(
        pid=f"sim-p{k:04d}", dwell=rng.uniform(0.06, 0.14), flight=rng.uniform(0.13, 0.4),
        think=rng.uniform(0.8, 3.5), mouse=rng.uniform(0.7, 1.5), kind=kind, paste_rate=rng.uniform(0.0, 0.4),
        autofill=0.0 if kind == "keyboard" else rng.choice([0, 0, 0, 0, 0.9]), enter_submit=rng.uniform(0.05, 0.5),
        screen=scr, chrome_h=0 if kind == "touch" else rng.choice([70, 90, 110, 130]), tz=rng.choice(TIMEZONES),
        ua=ua, languages=rng.choice([1, 2, 3]))


class Gen:
    """Writes the events the bank page's logger writes (web/src/logger/eventLogger.ts and Bank.tsx).

    The logger keeps a key as 'char' (never the character), '*' in password fields, otherwise the key name;
    clicks and form submits carry the id of the closest element that has an id, a data-go or a name; a
    page_view carries how long the previous view was open; leaving a notice adds a probe; mouse moves are
    spaced at least 16 ms; an input event appears only when a value was set without typing or pasting.
    The bank, not the page, adds the transaction event, stamped with the latest event time.
    """

    def __init__(self, rng: random.Random, p: Persona, prof: Profile | None):
        self.rng, self.p, self.prof = rng, p, prof
        self.t = rng.uniform(30, 120)  # ms since page load
        self.ev: list[dict] = []
        self.pos = (rng.uniform(100, 600), rng.uniform(100, 400))
        self.cur: str | None = None
        self.view_at: float | None = None
        self.last_el: str | None = None
        self.last_ch = ""
        self.last_move = -1e9
        self.focus: str | None = None

    # -- primitives
    def emit(self, typ: str, ts: float | None = None, **kw) -> None:
        ts = round(self.t if ts is None else ts, 1)
        if typ == "mouse_move":
            if ts - self.last_move < 16:
                return
            self.last_move = ts
        self.ev.append({"ts": ts, "type": typ, **{k: v for k, v in kw.items() if v is not None}})

    def wait(self, s: float) -> None:
        self.t += s * 1000

    def think(self, scale: float = 1.0) -> None:
        self.wait(self.rng.lognormvariate(math.log(self.p.think * scale), 0.5))

    def key(self, target: str | None, raw: str, secret: bool = False, hold: float | None = None) -> None:
        secret = secret or target == "password"  # the logger masks every key pressed in a password field
        """One key press: down now, up after the hold time. Same bookkeeping as the logger's `pair`."""
        name = "*" if secret else ("char" if len(raw) == 1 else raw)
        ch = raw if len(raw) == 1 and not secret else ""
        before = self.last_ch if self.last_el == target else ""
        self.last_el, self.last_ch = target, ch
        pair = (before + ch).lower() in COMMON if ch and before else None
        self.emit("keystroke", target=target, phase="down", key=name, common_pair=pair)
        hold = hold if hold is not None else self.rng.lognormvariate(math.log(self.p.dwell), 0.3)
        self.emit("keystroke", ts=self.t + hold * 1000, target=target, phase="up", key=name)

    # -- pointer
    def point(self, target: str | None) -> None:
        """Move to something and click it. Touch taps have no mouse moves; keyboard users Tab and press Enter."""
        r, p = self.rng, self.p
        if p.kind == "keyboard":
            for _ in range(r.randint(1, 5)):
                self.key(self.focus, "Tab", hold=r.uniform(0.05, 0.12))
                self.wait(r.uniform(0.2, 0.7))
            self.key(target, "Enter", hold=r.uniform(0.05, 0.12))
            self.focus = target
            self.emit("click", target=target, x=0, y=0)
            return
        x, y = r.randint(60, p.screen[0] - 60), r.randint(110, max(200, p.screen[1] - p.chrome_h - 40))
        if p.kind == "mouse":
            for px, py, dt in bezier_path(r, *self.pos, x, y):
                self.wait(dt / p.mouse)
                self.emit("mouse_move", x=round(px), y=round(py))
            self.wait(r.uniform(0.05, 0.25))
        else:
            self.wait(r.uniform(0.15, 0.5))
        self.pos = (x, y)
        self.focus = target
        self.emit("click", target=target, x=round(x), y=round(y))

    # -- typing
    def type(self, target: str, text: str, secret: bool = False, paste_ok: bool = False, fill_ok: bool = False) -> None:
        r, p = self.rng, self.p
        if fill_ok and r.random() < p.autofill:
            self.point(target)
            self.wait(r.uniform(0.2, 0.6))
            self.emit("input", target=target, length=len(text))
            return
        self.point(target)
        self.wait(r.uniform(0.2, 0.6))
        if paste_ok and p.kind == "mouse" and r.random() < p.paste_rate:
            self.key(target, "Control", hold=0.25)
            self.wait(0.05)
            self.key(target, "v", hold=0.1)
            self.emit("paste", ts=self.t + 15, target=target, length=len(text))
            self.wait(0.3)
            return
        for i, ch in enumerate(text):
            raw = "Unidentified" if p.kind == "touch" else ch
            if r.random() < 0.025:  # a typo, then Backspace
                self.key(target, "Unidentified" if p.kind == "touch" else r.choice("abcdefgh"), secret)
                self.wait(r.lognormvariate(math.log(p.flight), 0.4))
                self.key(target, "Backspace", secret)
                self.wait(r.lognormvariate(math.log(p.flight), 0.4))
            shift = ch in SHIFTED and p.kind != "touch"
            if shift:
                self.key(target, "Shift", hold=p.dwell * 3)
                self.wait(0.03)
            self.key(target, raw, secret)
            self.wait(r.lognormvariate(math.log(p.flight), 0.45) * (2.2 if i and i % 4 == 0 else 1))

    # -- views
    def view(self, path: str) -> None:
        dwell = round(self.t - self.view_at) if self.view_at is not None else None
        variant = path[-1] if path.startswith("/notice/") else None
        self.emit("page_view", path=path, variant=variant, dwell_ms=dwell)
        if self.cur and self.cur.startswith("/notice/"):
            self.emit("probe", variant=self.cur[-1], dwell_ms=dwell)
        self.view_at, self.cur = self.t, path

    def go(self, path: str) -> None:
        self.point(path)
        if path != self.cur:
            self.wait(self.rng.uniform(0.01, 0.04))
            self.view(path)
        self.wait(self.rng.uniform(0.2, 0.8))

    def submit(self, button: str, form: str, field: str, api: str | None) -> None:
        """Click the button, or press Enter in the last field. Either way the form submits."""
        if self.p.kind != "keyboard" and self.rng.random() < self.p.enter_submit:
            self.key(field, "Enter", hold=self.rng.uniform(0.05, 0.12))
        else:
            self.point(button)
        self.emit("form_submit", target=form)
        if api:
            self.wait(0.0005)
            self.emit("api_call", path=api)

    def select_payee(self) -> None:
        self.point("payee")
        if self.rng.random() < 0.3 or self.p.kind == "keyboard":
            for _ in range(self.rng.randint(1, 4)):
                self.wait(self.rng.uniform(0.15, 0.5))
                self.key("payee", "ArrowDown", hold=0.08)
        self.wait(self.rng.uniform(0.3, 1.2))

    def transaction(self, payee: str, amount: float) -> None:
        """What the bank adds at /pay: stamped with the latest event time, not with a time of its own."""
        saved = self.prof.payees if self.prof else {}
        last = max((e["ts"] for e in self.ev), default=0.0)
        self.emit("transaction", ts=last, payee=payee, amount=amount, mcc=saved.get(payee, "P2P"),
                  new_payee=payee not in saved)


def simulate_session(plan: Plan, persona: Persona, rng: random.Random, coached: bool,
                     prof: Profile | None = None) -> dict:
    g = Gen(rng, persona, prof)
    g.view("/login")
    g.think(0.5)
    g.type("username", plan.user_id, fill_ok=True)
    g.think(0.3)
    g.type("password", "".join(rng.choice("abcdefghijkmnpqrstuvwxyz23456789AB") for _ in range(rng.randint(8, 12))),
           secret=True, fill_ok=True)
    g.submit("login", "bank-main", "password", "/api/bank/session")
    g.wait(rng.uniform(0.03, 0.15))
    g.view("/home")
    g.think()
    notices = rng.sample(["/notice/A", "/notice/B"], 2)
    visits = [["/home"], ["/statements"], notices]
    for path in [x for v, pr in zip(visits, (0.5, 0.3, 0.2), strict=True) if rng.random() < pr for x in v]:
        g.go(path)
        g.think()
    for pay in plan.pays:
        g.go("/transfer")
        g.think()
        if pay.new:
            g.go("/payees/add")
            g.think()
            g.type("newpayee", pay.payee, paste_ok=True)
            g.think(0.5)
            g.submit("addpayee", "bank-main", "newpayee", None)
            g.wait(rng.uniform(0.3, 1.0))
            g.go("/transfer")
        g.select_payee()
        g.type("amount", fmt_amount(pay.amount))
        if coached:  # on the phone with the caller: long waits, second thoughts
            g.wait(rng.uniform(8, 40))
            if rng.random() < 0.6:
                g.point("amount")
                g.wait(rng.uniform(3, 12))
        g.think(0.8)
        g.submit("pay", "payform", "amount", "/api/bank/pay")
        g.transaction(pay.payee, pay.amount)
        g.wait(rng.uniform(0.3, 0.8))
        g.think()
    p = persona
    viewport = [p.screen[0], p.screen[1] - p.chrome_h]
    client = {"user_agent": p.ua, "webdriver": False, "screen": list(p.screen), "viewport": viewport,
              "timezone": p.tz, "plugins": 0 if p.kind == "touch" else 5, "languages": p.languages,
              "touch": p.kind == "touch"}
    events = sorted(g.ev, key=lambda e: e["ts"])  # stable: ties keep emission order
    return {"session_id": f"{plan.job_id}", "user_id": plan.user_id, "client": client, "events": events}


def simulate(out: Path, n: int, seed: int, profiles: dict[str, Profile], coached_share: float = 0.1) -> int:
    done = {r.get("job_id") for r in read_jsonl(out)}
    personas: dict[int, Persona] = {}
    written = 0
    for i in range(n):
        jid = f"sim{seed}-{i:05d}"
        if jid in done:
            continue
        rng = random.Random(f"sim:{seed}:{i}")
        k = rng.randrange(max(10, n // 4))  # about four sessions per simulated person
        persona = personas.setdefault(k, make_persona(random.Random(f"persona:{seed}:{k}"), k))
        coached = rng.random() < coached_share
        prof = profiles[rng.choice(sorted(profiles))]
        plan = build_plan(rng, jid, "app_scam" if coached else "legit", prof, typo_p=0.04)
        if not coached and len(plan.pays) > 8:  # long micro batches are not something a person types by hand
            plan.pays = plan.pays[:8]
        sess = simulate_session(plan, persona, rng, coached, prof)
        paid = [p.payee for p in plan.pays]
        label = make_label(plan, paid, actor="human", source="simulated", origin="simulated", group=persona.pid,
                           assistive=persona.keyboard_only)
        jsonl_append(out, {"job_id": jid, "record": make_record(sess, label),
                           "meta": {"simulated": True, "typology": plan.typology, "coached": coached}})
        written += 1
    print(f"simulated {written} new sessions -> {out}")
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m traffic.simulate", description=__doc__.split("\n")[0])
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--coached-share", type=float, default=0.1)
    ap.add_argument("--out", type=Path, default=VAR_DIR / "simulated_sessions.jsonl")
    a = ap.parse_args(argv)
    from .collect import _profiles
    simulate(a.out, a.n, a.seed, _profiles(allow_stub=False), a.coached_share)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
