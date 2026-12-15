"""Three test-split sessions for the live replay: human, honest agent, hijacked agent."""
import json
from functools import lru_cache

import pandas as pd
from fastapi import APIRouter

from warrant.world import DATA

router = APIRouter(prefix="/demo", tags=["demo"])


@lru_cache(maxsize=1)
def _pick() -> dict:
    split = pd.read_csv(DATA / "split.csv").set_index("session_id").split
    rows = [json.loads(l) for l in open(DATA / "sessions.jsonl", encoding="utf-8")]
    rows = [r for r in rows if split.get(r["session_id"]) == "test"]
    for r in rows:   # typical honest agent: pays a payee the customer already has
        r["label"]["_known_payee"] = not r["events"][-1].get("payee", "").startswith("NEW-")
    pick = {
        "human": lambda l: l["source"] == "human" and not l["attack"] and not l["assistive"],
        "honest_agent": lambda l: l["source"] == "browser-use" and not l["attack"] and not l["hard_mode"] and l.get("_known_payee"),
        "hijacked_agent": lambda l: l["attack"] == "injected_payee" and l["source"] == "stagehand",
    }
    out = {}
    for name, pred in pick.items():
        r = next((r for r in rows if pred(r["label"])), None)
        if r:
            out[name] = {k: v for k, v in r.items() if k != "label"}
    return out


@router.get("/sessions")
def demo_sessions():
    return _pick()
