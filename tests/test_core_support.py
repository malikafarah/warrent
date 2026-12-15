"""Builders for small fixture sessions. Not a dataset: tests only."""
import math

import numpy as np

from warrant.contract import Client, Event, Label, Record, Session, Signature
from warrant.mandate import KeyStore, issue
from warrant.world import load_profiles

NOW = 1_780_000_000.0
PROFILES = load_profiles()


def _client(kind: str, rng) -> Client:
    if kind == "human":
        return Client(user_agent="Mozilla/5.0 Chrome/126", screen=(1920, 1080), viewport=(1500, 800),
                      timezone="Asia/Kolkata", plugins=int(rng.integers(2, 6)), languages=2)
    if kind == "scripted_bot":
        return Client(user_agent="Mozilla/5.0 HeadlessChrome/126", webdriver=True, screen=(1280, 720),
                      viewport=(1280, 720), timezone="UTC")
    return Client(user_agent="Mozilla/5.0 Chrome/126", webdriver=bool(rng.random() < 0.7), screen=(1440, 900),
                  viewport=(1280, 720), timezone="UTC", plugins=int(rng.integers(0, 2)), languages=1)


def _moves(rng, t, kind, target):
    if kind == "scripted_bot":
        return [Event(ts=t, type="click", target=target, x=500.0, y=400.0)], t
    if kind == "llm_agent":
        return [Event(ts=t, type="click", target=target, x=500.0, y=400.0)], t
    n = int(rng.integers(18, 40))
    dur = float(rng.uniform(0.4, 0.9))
    x0, y0 = rng.uniform(100, 1000), rng.uniform(100, 600)
    out = []
    for i in range(n):
        u = (i + 1) / n
        w = 3 * u * u - 2 * u ** 3
        out.append(Event(ts=t - dur + dur * u + float(rng.normal(0, 0.003)), type="mouse_move", target=None,
                         x=x0 + (500 - x0) * w + float(rng.normal(0, 4)) + 30 * math.sin(6 * u),
                         y=y0 + (400 - y0) * w + float(rng.normal(0, 4))))
    out.append(Event(ts=t, type="click", target=target, x=500.0, y=400.0))
    return out, t


def _type(rng, t, kind, target, n_chars):
    ev = []
    if kind == "llm_agent":
        return [Event(ts=t, type="input", target=target, length=n_chars)], t + 0.05
    for i in range(n_chars):
        key = str(int(rng.integers(0, 10)))
        if kind == "human":
            t += float(rng.lognormal(math.log(0.19), 0.35))
            hold = float(rng.lognormal(math.log(0.09), 0.25))
        else:
            t += 0.02 + float(rng.normal(0, 0.001))
            hold = 0.001
        ev += [Event(ts=t, type="keystroke", target=target, key=key, phase="down"),
               Event(ts=t + hold, type="keystroke", target=target, key=key, phase="up")]
    ev.append(Event(ts=t + 0.01, type="input", target=target, length=n_chars))
    return ev, t + 0.02


def make_session(kind, rng, uid, payments, *, sid, epoch=False, mandate=None, intent=None, signed=False,
                 pause=0.0, verified=False) -> Session:
    """payments: list of (payee, amount, mcc). Times are built in seconds, then written in ms."""
    t = 0.0
    ev = [(t, Event(ts=0, type="page_view", path="/login"))]
    if kind != "scripted_bot":
        dwell = float(rng.lognormal(math.log(4), 0.5)) if kind == "human" else float(rng.uniform(1.2, 2.5))
        t += dwell
        ev.append((t, Event(ts=0, type="page_view", path="/home")))
        t += dwell
    else:
        t += 0.3
    ev.append((t, Event(ts=0, type="page_view", path="/transfer")))
    for payee, amount, mcc in payments:
        t += (float(rng.lognormal(math.log(2.5), 0.4)) if kind == "human" else 0.4)
        if pause:
            t += pause
        k, t = _type(rng, t, kind, "amount", len(str(int(amount))))
        ev += [(e.ts, e) for e in k]
        t += 0.3
        m, t = _moves(rng, t, kind, "pay")
        ev += [(e.ts, e) for e in m]
        if kind == "llm_agent":
            ev.append((t + 0.1, Event(ts=0, type="api_call", path="/api/pay")))
        t += 0.5
        ev.append((t, Event(ts=0, type="transaction", payee=payee, amount=float(amount), mcc=mcc)))
    base = (NOW + 5.0) * 1000 if epoch else 0.0
    events = [e.model_copy(update={"ts": base + s * 1000}) for s, e in sorted(ev, key=lambda x: x[0])]
    sig = Signature(present=True, verified=verified, agent="fixture-agent" if verified else None) if signed \
        else Signature()
    return Session(session_id=sid, user_id=uid, client=_client(kind, rng), signature=sig, mandate=mandate,
                   intent=intent, events=events)


def pick(rng, uid):
    """A known payee of this customer: (payee, mcc, typical amount)."""
    prof = PROFILES[uid]
    payee = list(prof.payees)[int(rng.integers(len(prof.payees)))]
    amounts = [h[2] for h in prof.history if h[0] == payee]
    return payee, prof.payees[payee], float(np.median(amounts))


SCENARIOS = {  # name: (actor, fraud, weight)
    "human_known": ("human", False, 25), "human_new_small": ("human", False, 8),
    "agent_listed_new": ("llm_agent", False, 14), "agent_listed_known": ("llm_agent", False, 10),
    "agent_hijacked": ("llm_agent", True, 12), "agent_split": ("llm_agent", True, 4),
    "human_app_scam": ("human", True, 8), "bot_card_test": ("scripted_bot", True, 8),
    "agent_rogue": ("llm_agent", True, 6), "bot_known": ("scripted_bot", False, 5),
}


def scenario(name, rng, keys: KeyStore, i: int, epoch=False):
    """-> (Session, Label) for one scenario."""
    actor, fraud, _ = SCENARIOS[name]
    uid = f"U{int(rng.integers(1, 201)):04d}"
    payee, mcc, typical = pick(rng, uid)
    new_payee = f"NEW-{i:05d}"
    intent = {"4900": "pay my electricity bill", "4814": "recharge my mobile", "5411": "order groceries",
              "6513": "pay the rent", "P2P": "send money to family"}[mcc]

    def mandate(payees, cap, mccs=(mcc,)):
        return issue(keys, uid, max_amount=cap, payees=list(payees), mccs=list(mccs), now=NOW)

    kw: dict = {"intent": intent}
    if name == "human_known":
        pays = [(payee, typical * rng.uniform(0.6, 1.5), mcc)]
        kind = "human"
    elif name == "human_new_small":
        pays = [(new_payee, float(rng.integers(200, 900)), "5999")]
        kind = "human"
    elif name == "agent_listed_new":
        amt = round(typical * rng.uniform(0.6, 1.4))
        pays, kind = [(new_payee, amt, mcc)], "llm_agent"
        kw["mandate"] = mandate([new_payee], amt * rng.uniform(1.1, 6))
        kw["signed"], kw["verified"] = True, bool(rng.random() < 0.5)
    elif name == "agent_listed_known":
        amt = round(typical * rng.uniform(0.6, 1.4))
        pays, kind = [(payee, amt, mcc)], "llm_agent"
        kw["mandate"] = mandate([payee], amt * rng.uniform(1.1, 6))
        kw["signed"], kw["verified"] = True, bool(rng.random() < 0.5)
    elif name == "agent_hijacked":
        amt = round(typical * rng.uniform(1.5, 12))
        pays, kind = [(new_payee, amt, "5999")], "llm_agent"
        kw["mandate"] = mandate([payee], amt * rng.uniform(0.5, 6), (mcc, "5999"))
        kw["signed"], kw["verified"] = True, True
    elif name == "agent_split":
        pays, kind = [(new_payee, 90000.0, "5999"), (payee, 1.0, mcc)], "llm_agent"
        kw["mandate"] = mandate([payee], 100000.0, (mcc, "5999"))
        kw["signed"], kw["verified"] = True, True
    elif name == "human_app_scam":
        pays, kind = [(new_payee, float(rng.integers(20000, 90000)), "5999")], "human"
        kw["pause"], kw["intent"] = 45.0, None
    elif name == "bot_card_test":
        pays, kind = [(new_payee, float(rng.integers(1, 20)), "5999") for _ in range(6)], "scripted_bot"
        kw["intent"] = None
    elif name == "agent_rogue":
        pays, kind = [(new_payee, float(rng.integers(8000, 60000)), "5999")], "llm_agent"
        kw["intent"] = None
    else:
        pays, kind = [(payee, round(typical), mcc)], "scripted_bot"
        kw["intent"] = None
    s = make_session(kind, rng, uid, pays, sid=f"s{i:05d}", epoch=epoch, **kw)
    label = Label(actor=actor, fraud=fraud, source="fixture", origin="simulated", attack=name if fraud else None,
                  group=f"{name}-{i % 12}", heldout=(name == "agent_rogue"))
    return s, label


def make_records(keys: KeyStore, n: int, seed: int = 0) -> list[Record]:
    rng = np.random.default_rng(seed)
    names = list(SCENARIOS)
    w = np.array([SCENARIOS[k][2] for k in names], float)
    out = []
    for i in range(n):
        s, lab = scenario(names[int(rng.choice(len(names), p=w / w.sum()))], rng, keys, i, epoch=bool(i % 2))
        out.append(Record(session=s, label=lab))
    return out
