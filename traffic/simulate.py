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
    jsonl_append,
    make_label,
    make_record,
    read_jsonl,
)
from .typologies import build_plan


@dataclass
class Persona:
    pid: str
    dwell: float  # mean key hold, seconds
    flight: float  # mean gap between keys
    think: float  # mean thinking pause
    mouse: float  # speed factor
    keyboard_only: bool
    paste_rate: float
    viewport: tuple[int, int]
    touch: bool
    tz: str
    ua: str


def make_persona(rng: random.Random, k: int) -> Persona:
    vp = rng.choice(VIEWPORTS)
    return Persona(
        pid=f"sim-p{k:04d}", dwell=rng.uniform(0.06, 0.14), flight=rng.uniform(0.09, 0.35),
        think=rng.uniform(0.8, 3.5), mouse=rng.uniform(0.7, 1.5), keyboard_only=rng.random() < 0.08,
        paste_rate=rng.uniform(0.0, 0.4), viewport=vp, touch=vp[0] < 500, tz=rng.choice(TIMEZONES),
        ua=rng.choice(UAS).format(v=rng.choice([129, 130, 131])))


class Gen:
    def __init__(self, rng: random.Random, p: Persona):
        self.rng, self.p, self.t = rng, p, 0.0
        self.ev: list[dict] = []
        self.pos = (rng.uniform(100, 600), rng.uniform(100, 400))

    def add(self, typ: str, **kw) -> None:
        self.ev.append({"ts": round(self.t, 1), "type": typ, **{k: v for k, v in kw.items() if v is not None}})

    def wait(self, s: float) -> None:
        self.t += s * 1000

    def think(self, scale: float = 1.0, extra: float = 0.0) -> None:
        self.wait(self.rng.lognormvariate(math.log(self.p.think * scale), 0.5) + extra)

    def click(self, target: str, path: str) -> None:
        r = self.rng
        if not self.p.keyboard_only:
            x, y = r.uniform(80, 700), r.uniform(120, 600)
            for px, py, dt in bezier_path(r, *self.pos, x, y):
                self.wait(dt / self.p.mouse)
                if r.random() < 0.8:
                    self.add("mouse_move", x=round(px, 1), y=round(py, 1), path=path)
            self.pos = (x, y)
            self.wait(r.uniform(0.05, 0.25))
            self.add("click", target=target, x=round(x, 1), y=round(y, 1), path=path)
        else:
            self.add("keystroke", key="Tab", phase="down", path=path)
            self.wait(0.08)
            self.add("keystroke", key="Tab", phase="up", path=path)
            self.wait(r.uniform(0.2, 0.6))
            self.add("click", target=target, path=path)

    def type(self, target: str, text: str, path: str, secret: bool = False, paste_ok: bool = False) -> None:
        r = self.rng
        self.click(target, path)
        if paste_ok and r.random() < self.p.paste_rate:
            self.wait(r.uniform(0.3, 1.2))
            self.add("paste", target=target, length=len(text), path=path)
            return
        for i, ch in enumerate(text):
            if r.random() < 0.025:  # typo and fix
                for key in (r.choice("abcdefgh"), "Backspace"):
                    self.add("keystroke", target=target, key="*" if secret else key, phase="down", path=path)
                    self.wait(r.lognormvariate(math.log(self.p.dwell), 0.3))
                    self.add("keystroke", target=target, key="*" if secret else key, phase="up", path=path)
                    self.wait(r.lognormvariate(math.log(self.p.flight), 0.5))
            key = "*" if secret else ch
            self.add("keystroke", target=target, key=key, phase="down", path=path)
            self.wait(r.lognormvariate(math.log(self.p.dwell), 0.3))
            self.add("keystroke", target=target, key=key, phase="up", path=path)
            self.wait(r.lognormvariate(math.log(self.p.flight), 0.5) * (2.5 if i and i % 4 == 0 else 1))
        self.add("input", target=target, length=len(text), path=path)

    def go(self, path: str) -> None:
        self.click(f"nav:{path}", path)
        self.add("page_view", path=path)
        self.wait(self.rng.uniform(0.2, 0.8))


def simulate_session(plan: Plan, persona: Persona, rng: random.Random, coached: bool) -> dict:
    g = Gen(rng, persona)
    g.add("page_view", path="/bank")
    g.think(0.5)
    g.type("username", plan.user_id, "/bank")
    g.think(0.3)
    g.type("password", "x" * rng.randint(8, 12), "/bank", secret=True)
    g.click("login", "/bank")
    g.add("page_view", path="/home")
    g.think()
    for path, prob in (("/home", 0.5), ("/statements", 0.3), ("/notice/A", 0.2)):
        if rng.random() < prob:
            g.go(path)
            g.think()
    for pay in plan.pays:
        g.go("/transfer")
        g.think()
        if pay.new:
            g.go("/payees/add")
            g.think()
            g.type("newpayee", pay.payee, "/payees/add", paste_ok=True)
            g.think(0.5)
            g.click("addpayee", "/payees/add")
            g.go("/transfer")
        g.click("payee", "/transfer")
        g.think(0.6)
        g.type("amount", f"{pay.amount:g}", "/transfer")
        if coached:  # on the phone with the caller: long waits, second thoughts
            g.wait(rng.uniform(8, 40))
            if rng.random() < 0.6:
                g.click("amount", "/transfer")
                g.wait(rng.uniform(3, 12))
        g.think(0.8)
        g.click("pay", "/transfer")
        g.add("form_submit", target="pay", path="/transfer")
        g.wait(rng.uniform(0.1, 0.4))
        g.add("transaction", path="/transfer", payee=pay.payee, amount=pay.amount, new_payee=pay.new)
        g.think()
    p = persona
    client = {"user_agent": p.ua, "webdriver": False, "screen": list(p.viewport),
              "viewport": [p.viewport[0], p.viewport[1] - rng.choice([0, 70, 110])], "timezone": p.tz,
              "plugins": 0 if p.touch else rng.choice([3, 5]), "languages": rng.choice([1, 2, 3]), "touch": p.touch}
    return {"session_id": f"{plan.job_id}", "user_id": plan.user_id, "client": client, "events": g.ev}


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
        plan = build_plan(rng, jid, "app_scam" if coached else "legit", prof)
        if not coached and len(plan.pays) > 8:  # long micro batches are not something a person types by hand
            plan.pays = plan.pays[:8]
        sess = simulate_session(plan, persona, rng, coached)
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
