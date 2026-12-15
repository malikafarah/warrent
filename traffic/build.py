"""Merge volunteers, collected browser sessions and simulated sessions into data/sessions.jsonl.

  python -m traffic.build

Each input line is either a Record or {job_id, record, meta}. Output lines are valid Record lines only.
Rows are rejected, with a reason, when they fail the contract, contradict their own label, or repeat a
session. Rejects go to data/rejected.jsonl. Counts are printed by origin, actor and fraud, and the brief's
minimums (1,000 sessions, 50 human) are checked against real data alone: volunteer and browser origins.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

from warrant.contract import ID, Record
from warrant.features import without_text

from .common import VAR_DIR

PRIVATE_KEYS = {"d", "p", "q", "dp", "dq", "qi", "private", "private_key", "privkey", "secret", "sk", "priv"}
MIN_TOTAL, MIN_HUMAN = 1000, 50
REAL = ("volunteer", "browser")


def _jwt_has_private(token: str) -> bool:
    parts = token.split(".")
    if len(parts) != 3:
        return False

    def keys(o) -> set:
        if isinstance(o, dict):
            return set(o) | set().union(*(keys(v) for v in o.values())) if o else set()
        if isinstance(o, list):
            return set().union(*(keys(v) for v in o)) if o else set()
        return set()

    for seg in parts[:2]:
        try:
            obj = json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)))
        except (ValueError, json.JSONDecodeError):
            return False
        if keys(obj) & PRIVATE_KEYS:
            return True
    return False


def check(rec: Record, source_kind: str) -> str | None:
    """Reason to reject, or None."""
    lab, ses = rec.label, rec.session
    if not lab.group.strip():
        return "empty_group"
    if lab.origin == "volunteer":
        if lab.actor != "human" or lab.fraud:
            return "volunteer_must_be_legitimate_human"
    elif lab.origin == "simulated":
        if lab.actor != "human":
            return "simulated_may_only_be_human"
        if lab.source != "simulated":
            return "simulated_source_mismatch"
    elif lab.origin == "browser":
        if lab.actor == "human":
            return "browser_origin_cannot_be_human"
        if lab.actor == "llm_agent" and not lab.source.startswith("agent:"):
            return "llm_agent_without_model"
        if lab.actor == "scripted_bot" and lab.source.startswith("agent:"):
            return "bot_with_agent_source"
    if source_kind == "volunteers" and lab.origin != "volunteer":
        return "wrong_origin_in_volunteers_file"
    if lab.actor == "human" and lab.hard_mode:
        return "human_with_hard_mode"
    if not any(e.type == "transaction" for e in ses.events) and lab.fraud:
        return "fraud_without_payment"
    return None


def load(path: Path, kind: str):
    if not path.exists():
        return
    for n, ln in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if ln.strip():
            yield kind, f"{path.name}:{n}", ln


def build(volunteers: Path, browser: Path, simulated: Path | None, out: Path, rejected: Path,
          keys_dir: Path | None = None) -> dict:
    seen_ids: set[str] = set()
    seen_ev: set[str] = set()
    kept: list[Record] = []
    rejects: list[dict] = []
    stripped = Counter()

    def reject(where: str, reason: str, detail: str = "") -> None:
        rejects.append({"where": where, "reason": reason, "detail": detail[:200]})

    sources = list(load(volunteers, "volunteers")) + list(load(browser, "browser"))
    if simulated:
        sources += list(load(simulated, "simulated"))
    for kind, where, ln in sources:
        try:
            obj = json.loads(ln)
        except json.JSONDecodeError as e:
            reject(where, "bad_json", str(e))
            continue
        raw = obj.get("record", obj) if isinstance(obj, dict) else None
        if not isinstance(raw, dict) or "session" not in raw or "label" not in raw:
            reject(where, "not_a_record")
            continue
        try:
            rec = Record.model_validate(raw)
            rec.session = without_text(rec.session)
        except ValidationError as e:
            reject(where, "schema", e.errors()[0]["msg"] + " at " + ".".join(map(str, e.errors()[0]["loc"])))
            continue
        extras = (set(raw) - {"session", "label"}) | (set(raw["session"]) - set(type(rec.session).model_fields)) \
            | (set(raw["label"]) - set(type(rec.label).model_fields))
        if extras:
            stripped["extra_fields"] += 1  # re-serialising below drops them
        if rec.session.mandate and _jwt_has_private(rec.session.mandate):
            rec.session.mandate = None
            stripped["mandate_private_material"] += 1
        why = check(rec, kind)
        if why:
            reject(where, why)
            continue
        sid = rec.session.session_id
        if sid in seen_ids:
            reject(where, "duplicate_session_id", sid)
            continue
        h = hashlib.sha256(json.dumps([rec.session.user_id, [e.model_dump(mode="json", exclude_none=True)
                                                                 for e in rec.session.events]],
                                      sort_keys=True).encode()).hexdigest()
        if h in seen_ev:
            reject(where, "duplicate_events", sid)
            continue
        seen_ids.add(sid)
        seen_ev.add(h)
        kept.append(rec)

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(r.model_dump_json() + "\n" for r in kept), encoding="utf-8")
    rejected.parent.mkdir(parents=True, exist_ok=True)
    rejected.write_text("".join(json.dumps(r) + "\n" for r in rejects), encoding="utf-8")
    summary = summarise(kept, rejects, stripped, out)
    if keys_dir is not None:
        summary["keys_copied"] = copy_public_keys(keys_dir, out.parent / "keys", {r.session.user_id for r in kept})
    return summary


def copy_public_keys(src: Path, dst: Path, users: set[str]) -> int:
    """Copy <id>.pub for customers in the dataset. Private .pem files are never read or copied."""
    n = 0
    for uid in sorted(users):
        pub = src / f"{uid}.pub"
        if pub.is_file() and re.fullmatch(ID, uid):
            dst.mkdir(parents=True, exist_ok=True)
            (dst / pub.name).write_bytes(pub.read_bytes())
            n += 1
    return n


def summarise(kept: list[Record], rejects: list[dict], stripped: Counter, out: Path) -> dict:
    c = lambda f: dict(Counter(f(r) for r in kept))
    real = [r for r in kept if r.label.origin in REAL]
    human_real = [r for r in real if r.label.actor == "human"]
    s = {
        "total": len(kept),
        "by_origin": c(lambda r: r.label.origin),
        "by_actor": c(lambda r: r.label.actor),
        "by_fraud": c(lambda r: "fraud" if r.label.fraud else "legit"),
        "by_origin_actor_fraud": c(lambda r: f"{r.label.origin}/{r.label.actor}/{'fraud' if r.label.fraud else 'legit'}"),
        "by_attack": c(lambda r: r.label.attack or "none"),
        "by_hard_mode": c(lambda r: r.label.hard_mode),
        "heldout": sum(r.label.heldout for r in kept),
        "groups": len({r.label.group for r in kept}),
        "rejected": dict(Counter(x["reason"] for x in rejects)),
        "stripped": dict(stripped),
        "real_total": len(real), "real_human": len(human_real),
        "meets_total_on_real_data": len(real) >= MIN_TOTAL,
        "meets_human_on_real_data": len(human_real) >= MIN_HUMAN,
    }
    out.with_name("sessions.counts.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
    return s


def show(s: dict) -> None:
    print(f"kept {s['total']} sessions, {s['groups']} groups, {s['heldout']} held out")
    for k in ("by_origin", "by_actor", "by_fraud", "by_origin_actor_fraud", "by_attack", "by_hard_mode"):
        print(f"{k:>24}: " + ", ".join(f"{a}={b}" for a, b in sorted(s[k].items(), key=lambda x: str(x[0]))))
    print(f"{'rejected':>24}: " + (", ".join(f"{a}={b}" for a, b in s["rejected"].items()) or "none"))
    if s["stripped"]:
        print(f"{'stripped':>24}: " + ", ".join(f"{a}={b}" for a, b in s["stripped"].items()))
    if "keys_copied" in s:
        print(f"{'public keys':>24}: {s['keys_copied']} copied to data/keys (only .pub)")
    ok_t, ok_h = s["meets_total_on_real_data"], s["meets_human_on_real_data"]
    print(f"real data alone (volunteer + browser): {s['real_total']} sessions, {s['real_human']} human")
    print(f"  >= {MIN_TOTAL} sessions: {'MET' if ok_t else 'NOT MET'}   >= {MIN_HUMAN} human: {'MET' if ok_h else 'NOT MET'}")
    sim = s["by_origin"].get("simulated", 0)
    if sim:
        print(f"  {sim} simulated sessions are in the file but do not count toward either minimum")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m traffic.build", description=__doc__.split("\n")[0])
    ap.add_argument("--volunteers", type=Path, default=VAR_DIR / "volunteers.jsonl")
    ap.add_argument("--browser", type=Path, default=VAR_DIR / "browser_sessions.jsonl")
    ap.add_argument("--simulated", type=Path, default=VAR_DIR / "simulated_sessions.jsonl")
    ap.add_argument("--no-simulated", action="store_true")
    ap.add_argument("--out", type=Path, default=Path("data/sessions.jsonl"))
    ap.add_argument("--rejected", type=Path, default=Path("data/rejected.jsonl"))
    ap.add_argument("--keys-dir", type=Path, default=VAR_DIR / "keys", help="where the bank keeps <id>.pub/.pem")
    ap.add_argument("--strict", action="store_true", help="exit 1 if the real-data minimums are not met")
    a = ap.parse_args(argv)
    s = build(a.volunteers, a.browser, None if a.no_simulated else a.simulated, a.out, a.rejected, a.keys_dir)
    show(s)
    if a.strict and not (s["meets_total_on_real_data"] and s["meets_human_on_real_data"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
