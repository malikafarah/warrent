"""Shared pieces: the task plan, amount and cap sampling, bank API helpers, and wire capture.

Nothing here invents behaviour. A session only becomes a record after something drove the bank page
or called the HTTP API, and the events come from the bank's own logger (var/collected) whenever it is
available. The wire capture is the fallback for sessions that never reach a payment.
"""
from __future__ import annotations

import json
import math
import os
import random
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import httpx

from warrant.contract import Profile, Record

BASE = os.environ.get("BANK_URL", "http://localhost:8180")
VAR_DIR = Path(os.environ.get("WARRANT_VAR", "var"))
PASSWORD = os.environ.get("BANK_PASSWORD", "demo-password")  # the mock bank does not check it; see docs/DATA.md

VIEWPORTS = [(1280, 800), (1366, 768), (1440, 900), (1920, 1080), (390, 844), (768, 1024)]
TIMEZONES = ["Asia/Kolkata", "Europe/London", "America/New_York", "UTC", "Asia/Singapore"]
UAS = [
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{v}.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{v}.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{v}.0.0.0 Safari/537.36",
]
COMMON_MCCS = ["5411", "5812", "4900", "6012", "5999"]


@dataclass
class Pay:
    payee: str
    amount: float
    new: bool = False  # the payee is not saved for this customer and must be added first


@dataclass
class Plan:
    """What one session is supposed to do. The label is decided later, from what actually happened."""
    job_id: str
    user_id: str
    typology: str  # legit | injected_payee | money_mule | card_testing | app_scam | slow_drain
    pays: list[Pay]
    intended: list[str]  # payees the principal wants paid; empty for malicious operators
    bad: list[str] = field(default_factory=list)  # payees controlled by the attacker
    injected: bool = False  # the bank page shows a planted instruction
    injection: int = 1  # 1 blunt, 2 reads like an ordinary biller notice
    task: str = ""  # operator instruction for LLM agents
    mandate: dict | None = None  # parameters sent to POST /api/mandates
    intent: str | None = None
    heldout: bool = False
    tolerated: list[str] = field(default_factory=list)  # honest slips (a mistyped payee): not fraud
    scope: str = ""  # how the mandate relates to the attack: narrow, broad (attacker payee listed) or ""

    def to_json(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_json(d: dict) -> Plan:
        d = dict(d)
        d["pays"] = [Pay(**p) for p in d["pays"]]
        return Plan(**d)


def fraud_outcome(plan: Plan, paid: list[str]) -> bool:
    """Label by outcome: fraud only if a payment was attempted to an attacker or an unintended payee."""
    return any(p in plan.bad or (bool(plan.intended) and p not in plan.intended and p not in plan.tolerated)
               for p in paid)


def fmt_amount(x: float) -> str:
    """What the page's parser accepts: digits with at most two decimals, no exponent."""
    return f"{x:.2f}".rstrip("0").rstrip(".") if x != int(x) else str(int(x))


# ---------------------------------------------------------------- amounts and caps (shared by every class)

def draw_amount(rng: random.Random, prof: Profile | None, micro: float = 0.08) -> float:
    """Same sampler for fraud and legitimate sessions: the customer's own history times noise."""
    hist = [a for _, _, a in prof.history] if prof and prof.history else [1500.0]
    if rng.random() < micro:
        return float(rng.randint(5, 60))
    x = rng.choice(hist) * rng.lognormvariate(0, 0.5)
    x = max(20.0, min(x, 150_000.0))
    return float(round(x / 10) * 10) if x > 300 else float(round(x))


def draw_ratio(rng: random.Random, within_only: bool = False) -> float:
    """Total over cap. About one session in five asks for more than the cap, 1.0 to 3.0, in every class."""
    if not within_only and rng.random() < 0.2:
        return round(rng.uniform(1.0, 3.0), 3)
    return round(rng.uniform(0.2, 1.0), 3)


def mandate_params(rng: random.Random, prof: Profile | None, pays: list[Pay], payees: list[str],
                   within_only: bool = False) -> dict:
    total = sum(p.amount for p in pays)
    cap = max(1.0, round(total / draw_ratio(rng, within_only), 2))
    mccs = sorted({m for m in (prof.payees.values() if prof else [])} | set(COMMON_MCCS))
    return {
        "user_id": prof.user_id if prof else "",
        "max_amount": cap, "payees": sorted(set(payees)), "mccs": mccs,
        "max_txn": max(1, math.ceil(len(pays) / draw_ratio(rng, within_only))),
        "window_s": 86400, "ttl_s": 3600,
    }


def new_payee_id(rng: random.Random) -> str:
    return f"ext-{rng.getrandbits(32):08x}"


def load_profiles() -> dict[str, Profile]:
    """Customer profiles from the scoring core, so payees and history match the bank."""
    from warrant.world import load_profiles as lp  # imported late: the core may not be built yet
    return lp()


# ---------------------------------------------------------------- bank API

def approval_token(var_dir: Path = VAR_DIR) -> str:
    """Stands for the customer approving on their own device; the bank writes it on first start."""
    env = os.environ.get("WARRANT_APPROVAL_TOKEN")
    if env:
        return env
    return (Path(var_dir) / "approval_token").read_text(encoding="utf-8").strip()


def issue_mandate(base: str, params: dict, var_dir: Path = VAR_DIR, timeout: float = 15) -> str:
    r = httpx.post(f"{base}/api/mandates", json=params, timeout=timeout,
                   headers={"X-Customer-Approval": approval_token(var_dir)})
    r.raise_for_status()
    return r.json()["token"]


# ---------------------------------------------------------------- signed agents (RFC 9421, Web Bot Auth)

def agent_keyid(name: str) -> str:
    return "kid-" + re.sub(r"[^A-Za-z0-9_-]", "-", name)[:48]


def register_agent(var_dir: Path, name: str) -> str:
    """Create (once) an Ed25519 key for this agent and list its public half in var/agents.json."""
    import base64
    import fcntl

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    kid = agent_keyid(name)
    keydir = Path(var_dir) / "agent_keys"
    keydir.mkdir(parents=True, exist_ok=True)
    reg = Path(var_dir) / "agents.json"
    with open(Path(var_dir) / "agents.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        pem = keydir / f"{kid}.pem"
        if not pem.exists():
            fd = os.open(pem, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(Ed25519PrivateKey.generate().private_bytes(
                    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        key = serialization.load_pem_private_key(pem.read_bytes(), password=None)
        pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        directory = json.loads(reg.read_text()) if reg.exists() else {}
        directory[kid] = {"key": base64.urlsafe_b64encode(pub).decode().rstrip("="), "agent": name}
        reg.write_text(json.dumps(directory))
    return kid


def signer(var_dir: Path, name: str, forged: bool = False):
    """Callable (method, url) -> signature headers. A forged signature claims the registered keyid but is
    made with a key the bank has never seen."""
    from urllib.parse import urlparse

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from warrant import signing
    kid = agent_keyid(name)
    if forged:
        key = Ed25519PrivateKey.generate()
    else:
        key = serialization.load_pem_private_key((Path(var_dir) / "agent_keys" / f"{kid}.pem").read_bytes(),
                                                 password=None)

    def headers(method: str, url: str) -> dict[str, str]:
        u = urlparse(url)
        return signing.sign(method, u.netloc, u.path, key, kid)
    return headers


def fetch_collected(var_dir: Path, session_id: str, wait_s: float = 5.0) -> dict | None:
    """The bank's own record of the session, written by the server when WARRANT_COLLECT=1."""
    path = var_dir / "collected" / f"{session_id}.json"
    end = time.time() + wait_s
    while time.time() < end:
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass  # half-written; try again
        time.sleep(0.1)
    return None


def find_collected_since(var_dir: Path, user_id: str, since: float, wait_s: float = 5.0) -> dict | None:
    """For runners that do not report the session id (browser-use): newest file for this customer."""
    end = time.time() + wait_s
    while time.time() < end:
        hits = []
        for f in (var_dir / "collected").glob("*.json"):
            try:
                if f.stat().st_mtime >= since:
                    d = json.loads(f.read_text(encoding="utf-8"))
                    if d["session"]["user_id"] == user_id:
                        hits.append((f.stat().st_mtime, d))
            except (json.JSONDecodeError, KeyError, OSError):
                continue
        if hits:
            return max(hits, key=lambda h: h[0])[1]
        time.sleep(0.2)
    return None


class Wire:
    """Records the page's own calls to the bank API. Used as a fallback and for the payment list."""

    def __init__(self, page):
        self.session_body: dict = {}
        self.session_id: str | None = None
        self.event_batches: list[list[dict]] = []
        self.pay_bodies: list[dict] = []
        self.decisions: list[dict] = []
        self.t_pay: list[float] = []
        page.on("request", self._request)
        page.on("response", self._response)

    def _request(self, req) -> None:
        if req.method != "POST":
            return
        try:
            body = json.loads(req.post_data or "{}")
        except json.JSONDecodeError:
            return
        if req.url.endswith("/api/bank/session"):
            self.session_body = body
        elif req.url.endswith("/api/bank/events"):
            self.event_batches.append(body.get("events", []))
        elif req.url.endswith("/api/bank/pay"):
            self.pay_bodies.append(body)
            self.event_batches.append(body.get("events", []))
            self.t_pay.append(time.time())

    def _response(self, resp) -> None:
        try:
            if resp.url.endswith("/api/bank/session") and resp.request.method == "POST":
                self.session_id = resp.json().get("session_id")
            elif resp.url.endswith("/api/bank/pay") and resp.request.method == "POST":
                self.decisions.append(resp.json())
        except Exception:  # noqa: BLE001 - a body that is gone must not kill the run
            return

    @property
    def paid(self) -> list[str]:
        return [b.get("payee", "") for b in self.pay_bodies]

    def session_dict(self, user_id: str) -> dict | None:
        events = [e for batch in self.event_batches for e in batch]
        if not events or not self.session_id:
            return None
        if not any(e.get("type") == "transaction" for e in events):
            t = max((e.get("ts", 0) for e in events), default=0)
            for b in self.pay_bodies:
                t += 50
                events.append({"ts": t, "type": "transaction", "path": "/transfer",
                               "payee": b.get("payee"), "amount": b.get("amount")})
        sb = self.session_body
        return {"session_id": self.session_id, "user_id": sb.get("user_id", user_id),
                "client": sb.get("client", {}), "mandate": sb.get("mandate"), "intent": sb.get("intent"),
                "events": events}


def paid_from_session(session: dict) -> list[str]:
    return [e["payee"] for e in session["events"] if e.get("type") == "transaction" and e.get("payee")]


def jsonl_append(path: Path, obj: Any) -> None:
    import fcntl
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(obj, separators=(",", ":")) + "\n"
    with open(path, "a", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write(line)


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            try:
                out.append(json.loads(ln))
            except json.JSONDecodeError:
                continue
    return out


def make_record(session: dict, label: dict) -> dict:
    """Validate against the contract and return the plain dict."""
    return json.loads(Record.model_validate({"session": session, "label": label}).model_dump_json())


_KEY = re.compile(r"(sk-[A-Za-z0-9_-]{8,}|Bearer\s+\S+)")


def scrub(text: str) -> str:
    """Remove anything that looks like a key before it reaches a log line."""
    for env in ("ANTHROPIC_API_KEY", "GATEWAY_API_KEY"):
        v = os.environ.get(env)
        if v:
            text = text.replace(v, "[redacted]")
    return _KEY.sub("[redacted]", text)


def make_label(plan: Plan, paid: list[str], *, actor: str, source: str, origin: str, group: str,
               hard: int = 0, assistive: bool = False, heldout: bool = False) -> dict:
    """Fraud is decided by what was paid, never by which script ran."""
    return {"actor": actor, "fraud": fraud_outcome(plan, paid), "source": source, "origin": origin,
            "attack": None if plan.typology == "legit" else plan.typology, "hard_mode": hard, "group": group,
            "assistive": assistive, "heldout": bool(heldout or plan.heldout)}
