"""Simulated humans must have the same event shapes as the bank page's logger.

tests/fixtures/real_browser_session.json was recorded from a real Chromium driving the real /bank page
(web/src/logger/eventLogger.ts), through the real API with WARRANT_COLLECT=1.
"""
import itertools
import json
import random
from collections import defaultdict
from pathlib import Path

import pytest

from traffic.collect import stub_profiles
from traffic.simulate import make_persona, simulate_session
from traffic.typologies import build_plan

REAL = json.loads((Path(__file__).parent / "fixtures" / "real_browser_session.json").read_text())
PROFILES = stub_profiles()


def shapes(events):
    out = defaultdict(set)
    for e in events:
        out[e["type"]].add(frozenset(k for k, v in e.items() if v is not None and k not in ("ts", "type")))
    return out


def fields(events):
    out = defaultdict(set)
    for e in events:
        out[e["type"]] |= {k for k, v in e.items() if v is not None and k not in ("ts", "type")}
    return out


def sims(n=120, coached=False):
    out = []
    for i in range(n):
        rng = random.Random(i)
        prof = PROFILES[f"U{1 + i % 200:04d}"]
        persona = make_persona(random.Random(f"p{i % 30}"), i % 30)
        plan = build_plan(rng, f"s{i}", "app_scam" if coached else "legit", prof, typo_p=0.04)
        plan.pays = plan.pays[:6]
        out.append(simulate_session(plan, persona, rng, coached, prof))
    return out


SIMS = sims()
ALL = [e for s in SIMS for e in s["events"]]


def test_fixture_is_a_real_recording():
    assert REAL["client"]["webdriver"] is True and len(REAL["events"]) > 200
    assert REAL["events"][0]["path"] == "/login"


def test_event_types_match_the_logger():
    real, sim = fields(REAL["events"]), fields(ALL)
    # the real recording has no paste (Playwright cannot paste); its shape comes from eventLogger.ts
    assert set(sim) - {"paste"} == set(real)
    assert fields([e for e in ALL if e["type"] == "paste"])["paste"] <= {"target", "length"}
    for typ, f in sim.items():
        if typ != "paste":
            assert f <= real[typ], (typ, f - real[typ])
    # every field the real logger fills in appears in the simulation too
    for typ, f in real.items():
        assert f <= sim[typ] | {"x", "y"}, (typ, f - sim[typ])


def test_values_match_the_logger():
    for e in ALL:
        t = e["type"]
        if t == "keystroke":
            assert e["key"] in {"char", "*", "Shift", "Backspace", "Tab", "Enter", "Control", "ArrowDown",
                                "Unidentified"}
            assert e["phase"] in ("down", "up") and "path" not in e
        if t == "api_call":
            assert e["path"] in {"/api/bank/session", "/api/bank/pay"}
        if t == "form_submit":
            assert e["target"] in {"bank-main", "payform"}
        if t in ("click", "mouse_move"):
            assert isinstance(e["x"], int) and isinstance(e["y"], int)
        if t == "transaction":
            assert e["mcc"] and isinstance(e["new_payee"], bool) and "path" not in e
    real_targets = {e.get("target") for e in REAL["events"] if e["type"] == "click"}
    assert {"username", "password", "login"} <= real_targets
    assert {e["target"] for e in ALL if e["type"] == "click"} >= {"username", "login", "pay", "/transfer"}


def test_secrets_are_masked_like_the_logger():
    for s in SIMS:
        for e in s["events"]:
            if e["type"] == "keystroke" and e.get("target") == "password":
                assert e["key"] == "*" and "common_pair" not in e


def test_session_structure_matches():
    for s in SIMS:
        ev = s["events"]
        assert ev[0]["type"] == "page_view" and ev[0]["path"] == "/login" and "dwell_ms" not in ev[0]
        assert [e["ts"] for e in ev] == sorted(e["ts"] for e in ev)
        moves = [e["ts"] for e in ev if e["type"] == "mouse_move"]
        assert all(b - a >= 16 for a, b in itertools.pairwise(moves))
        views = [e for e in ev if e["type"] == "page_view"]
        assert views[1]["path"] == "/home" and all("dwell_ms" in v for v in views[1:])
        for i, e in enumerate(ev):
            if e["type"] == "transaction":
                # the bank stamps a payment with the latest event time, and puts it right after the api_call
                assert e["ts"] == max(x["ts"] for x in ev[:i])
            if e["type"] == "probe":
                assert ev[i - 1]["type"] == "page_view" and e["variant"] in ("A", "B")
        # a notice view is always followed by a probe when the next view opens
        notices = [i for i, e in enumerate(ev) if e["type"] == "page_view" and e["path"].startswith("/notice/")]
        for i in notices:
            if i + 1 < len(ev):
                assert any(x["type"] == "probe" for x in ev[i + 1:])


def test_no_input_events_alongside_typing_of_the_same_field():
    # the logger suppresses `input` when keystrokes or a paste already describe the value
    for s in SIMS:
        typed = {e["target"] for e in s["events"] if e["type"] in ("keystroke", "paste") and e.get("target")}
        for e in s["events"]:
            if e["type"] == "input":
                assert e["target"] not in typed or e["target"] in ("username", "password")


def test_kinds_of_people_are_covered():
    kinds = {make_persona(random.Random(f"p{i}"), i).kind for i in range(200)}
    assert kinds == {"mouse", "touch", "keyboard"}
    assert any(e["key"] == "Unidentified" for e in ALL if e["type"] == "keystroke")
    assert any(e["type"] == "paste" for e in ALL) or pytest.skip("no paste in this sample")
