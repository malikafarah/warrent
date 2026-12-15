"""Session features.

`behaviour` feeds the actor model. Time is normalised to the first event and converted to seconds, so
epoch and relative timestamps give identical features. Raw keystrokes and pointer paths are reduced to
summary numbers; where possible they are ratios, not counts.

`risk` feeds the fraud model together with FRAUD_BEHAVIOUR. Click and page counts and the
amount/cap ratio are not fraud features: a payee listed in a valid mandate is permission evidence, a new
payee outside it is not.
"""
import itertools
import math
from collections import Counter

import numpy as np

from .contract import Event, MandateResult, Profile, Session
from .intent import IntentFit

FRAUD_BEHAVIOUR = ("canary_hit", "probe_ratio", "coached_pause")
COMMON = {"th", "he", "in", "er", "an", "re", "on", "at", "en", "nd", "ti", "es", "or", "te"}
CLICK_PATH_S = 1.5
LONG_PAUSE_S = 2.0
COMPONENTS = ("payment", "payee", "mandate", "intent", "behaviour")


def without_text(session: Session) -> Session:
    """The same session with typed characters replaced by 'char', keeping only what the features need."""
    last: dict[str | None, str] = {}
    previous_target = None
    out = []
    for e in sorted(session.events, key=lambda e: e.ts):
        if e.type != "keystroke" or not e.key:
            out.append(e)
            continue
        printable, update = len(e.key) == 1 and e.key != "*", {}
        if e.phase != "up":
            before = last.get(e.target) if previous_target == e.target else None
            if printable and before:
                update["common_pair"] = (before + e.key).lower() in COMMON
            last[e.target] = e.key if printable else ""
            previous_target = e.target
        if printable:
            update["key"] = "char"
        out.append(e.model_copy(update=update))
    return session.model_copy(update={"events": out})


def user_timeline(session: Session) -> tuple[list[tuple[float, Event]], list[int]]:
    """User events in seconds from the first one, and for each payment the index of the user event before it.

    The bank stamps a payment with the last event's time, so a payment's own timestamp is never read.
    """
    ev = sorted(session.events, key=lambda e: e.ts)
    user = [e for e in ev if e.type != "transaction"]
    if not user:
        return [((e.ts - ev[0].ts) / 1000.0, e) for e in ev], [0] * len(session.payments())
    anchors, seen = [], 0
    for e in ev:
        if e.type == "transaction":
            anchors.append(seen - 1)
        else:
            seen += 1
    return [((e.ts - user[0].ts) / 1000.0, e) for e in user], anchors


def _cv(a) -> float:
    a = np.asarray(a, float)
    return float(a.std() / a.mean()) if a.size >= 2 and a.mean() > 0 else -1.0


def _entropy(a, bins: int = 8) -> float:
    a = np.asarray(a, float)
    if a.size < 3:
        return -1.0
    h, _ = np.histogram(a, bins=bins)
    p = h[h > 0] / h.sum()
    return float(-(p * np.log2(p)).sum())


def _typing(rows) -> dict[str, float]:
    keys = [(t, e) for t, e in rows if e.type == "keystroke"]
    pending: dict[tuple, list[float]] = {}
    holds: list[float] = []
    downs = []
    for t, e in keys:
        k = (e.target, e.key)
        if e.phase == "up":
            if pending.get(k):
                holds.append(t - pending[k].pop(0))
        else:
            pending.setdefault(k, []).append(t)
            downs.append((t, e))
    flights, fast, slow = [], [], []
    for (t0, a), (t1, b) in itertools.pairwise(downs):
        if a.target == b.target and t1 - t0 < 3.0:
            flights.append(t1 - t0)
            if b.common_pair is not None:
                (fast if b.common_pair else slow).append(t1 - t0)
    f = np.asarray(flights)
    typed = Counter(e.target for _, e in downs)
    entered = {e.target: e.length or 0 for _, e in rows if e.type in ("input", "paste")}
    pasted = {e.target for _, e in rows if e.type == "paste"}
    fields = set(typed) | set(entered)
    chars = sum(entered.values())
    return {
        "hold_cv": _cv(holds),
        "hold_zero_share": float(np.mean(np.asarray(holds) < 0.005)) if holds else -1.0,
        "flight_cv": _cv(flights),
        "flight_entropy": _entropy(flights),
        "flight_human_z": abs(math.log(float(np.median(f))) - math.log(0.19)) / 0.5
        if f.size and np.median(f) > 0 else -1.0,
        "flight_burst_share": float(np.mean(f < 0.02)) if f.size else -1.0,
        "bigram_ratio": float(np.median(slow) / np.median(fast))
        if len(fast) >= 2 and len(slow) >= 2 and np.median(fast) > 0 else -1.0,
        "backspace_rate": sum(e.key == "Backspace" for _, e in downs) / len(downs) if downs else -1.0,
        "instant_fill_share": len(set(entered) - set(typed)) / len(fields) if fields else -1.0,
        "paste_share": len(pasted) / len(fields) if fields else -1.0,
        "chars_per_key": math.log1p(min(chars / (len(downs) + 1), 50.0)),
    }


def _pointer(rows, diag: float) -> dict[str, float]:
    moves = [(t, e.x, e.y) for t, e in rows if e.type == "mouse_move" and e.x is not None and e.y is not None]
    clicks = [t for t, e in rows if e.type == "click"]
    mt = np.array([m[0] for m in moves])
    mx = np.array([m[1] for m in moves])
    my = np.array([m[2] for m in moves])
    teleports, straight, speed, jerk = 0, [], [], []
    for t in clicks:
        hi, lo = np.searchsorted(mt, t, "right"), np.searchsorted(mt, t - CLICK_PATH_S, "left")
        if hi - lo < 3:
            teleports += 1
            continue
        xs, ys, ts = mx[lo:hi], my[lo:hi], mt[lo:hi]
        seg = np.hypot(np.diff(xs), np.diff(ys))
        length = seg.sum()
        straight.append(math.hypot(xs[-1] - xs[0], ys[-1] - ys[0]) / length if length > 0 else 1.0)
        v = seg / np.maximum(np.diff(ts), 1e-3)
        speed.append(float(v.mean()) / diag)
        if v.size > 2 and v.mean() > 0:
            jerk.append(float(np.std(np.diff(v)) / v.mean()))
    dt = np.diff(mt)
    return {
        "teleport_click_share": teleports / len(clicks) if clicks else -1.0,
        "path_straightness": float(np.mean(straight)) if straight else -1.0,
        "mouse_speed": float(np.mean(speed)) if speed else -1.0,
        "mouse_jerk": float(np.mean(jerk)) if jerk else -1.0,
        "move_interval_cv": _cv(dt),
        "moves_per_click": min(len(moves) / len(clicks), 200.0) if clicks else -1.0,
    }


def _coached_pause(rows, anchors: list[int]) -> float:
    """Longest gap between consecutive user events since the previous payment, up to each payment."""
    best, start = 0.0, 0
    for a in anchors:
        a = max(a, start)
        best = max([best] + [rows[i + 1][0] - rows[i][0] for i in range(start, min(a, len(rows) - 1))])
        start = a
    return math.log1p(best)


def _navigation(rows, anchors: list[int], total: float) -> dict[str, float]:
    pages = [(t, e) for t, e in rows if e.type == "page_view"]
    dwell = np.diff([t for t, _ in pages] + [total]) if pages else np.array([])
    paths = {e.path for _, e in pages}
    gaps = np.diff([t for t, _ in rows])
    probes: dict[str, list[float]] = {"A": [], "B": []}
    for _, e in rows:
        if e.type == "probe" and e.variant in probes and e.dwell_ms:
            probes[e.variant].append(e.dwell_ms)
    n = len(rows)
    return {
        "dwell_cv": _cv(dwell),
        "dwell_entropy": _entropy(dwell, 6),
        "deep_link": float(bool(pages) and "/home" not in paths),
        "explored": float(bool(paths & {"/offers", "/statements", "/profile"})),
        "pay_position": (anchors[0] + 1) / n if anchors else -1.0,
        "gap_cv": _cv(gaps),
        "max_idle_s": math.log1p(float(gaps.max())) if gaps.size else 0.0,
        "long_pause_share": float(np.mean(gaps > LONG_PAUSE_S)) if gaps.size else 0.0,
        "events_per_s": math.log1p(n / max(total, 1.0)),
        "api_call_share": sum(e.type == "api_call" for _, e in rows) / n,
        "probe_ratio": float(np.mean(probes["B"]) / np.mean(probes["A"])) if probes["A"] and probes["B"] else -1.0,
        "canary_hit": float(any(e.type == "canary" for _, e in rows)),
        "coached_pause": _coached_pause(rows, anchors),
    }


def _client(session: Session) -> dict[str, float]:
    c = session.client
    return {
        "fp_webdriver": float(c.webdriver),
        "fp_headless_ua": float("headless" in c.user_agent.lower()),
        "fp_empty_ua": float(not c.user_agent),
        "fp_plugins": float(min(c.plugins, 10)),
        "fp_languages": float(min(c.languages, 5)),
        "fp_default_viewport": float(tuple(c.viewport) in ((1280, 720), (800, 600))),
        "fp_viewport_eq_screen": float(c.screen != (0, 0) and tuple(c.viewport) == tuple(c.screen)),
        "fp_tz_utc": float(c.timezone == "UTC"),
        "fp_touch": float(c.touch),
    }


def behaviour(session: Session) -> dict[str, float]:
    rows, anchors = user_timeline(without_text(session))
    total = rows[-1][0]
    w, h = session.client.viewport if any(session.client.viewport) else (1000, 1000)
    return {**_typing(rows), **_pointer(rows, math.hypot(w, h)), **_navigation(rows, anchors, total), **_client(session)}


def risk(session: Session, profile: Profile, mandate: MandateResult, fit: IntentFit | None) -> dict[str, float]:
    pays = session.payments()
    n = len(pays)
    amounts = [p.amount or 0.0 for p in pays]
    total = sum(amounts)
    hist = [h[2] for h in profile.history]
    median = float(np.median(hist)) if hist else 0.0
    known_payees = set(profile.payees) | {h[0] for h in profile.history}
    known_mcc = set(profile.payees.values()) | {h[1] for h in profile.history}
    new = [p.payee not in known_payees for p in pays]
    new_share = sum(new) / n if n else 0.0
    listed = float(mandate.payee_listed and mandate.status in ("ok", "breach"))
    codes = {v.code for v in mandate.violations}
    rows, anchors = user_timeline(session)
    gaps = np.diff([rows[max(a, 0)][0] for a in anchors])
    f: dict[str, float] = {
        "n_payments_log": math.log1p(n),
        "total_log": math.log1p(total),
        "max_log": math.log1p(max(amounts, default=0.0)),
        "max_vs_median": max(-5.0, min(8.0, math.log((max(amounts, default=0.0) + 1) / (median + 1)))) if hist else 0.0,
        "tiny_share": sum(a < 0.05 * median for a in amounts) / n if n and median > 0 else 0.0,
        "pay_gap_min_log": math.log1p(float(gaps.min())) if gaps.size else -1.0,
        "new_payee_share": new_share,
        "new_listed_share": new_share * listed,
        "new_unlisted_share": new_share * (1 - listed),
        "new_mcc_share": sum((p.mcc or profile.payees.get(p.payee or "")) not in known_mcc for p in pays) / n
        if n else 0.0,
        "mandate_present": float(mandate.status != "none"),
        "mandate_breach": float(mandate.status == "breach"),
        "mandate_invalid": float(mandate.status == "invalid"),
        "payee_listed": listed,
        "viol_cap": float("R06" in codes),
        "viol_payee": float("R07" in codes),
        "viol_mcc": float("R08" in codes),
        "viol_rate": float("R09" in codes),
        "has_intent": float(bool(session.intent)),
    }
    parts = [fit.score(profile, session.intent, p) for p in pays] if fit else []
    for k in ("llr", "payee", "mcc", "amount"):
        f[f"intent_{k}_min"] = min((s[k] for s in parts), default=0.0)
    f["intent_unnamed_share"] = sum(s["named"] == 0 for s in parts) / n if n else 0.0
    f["intent_over_stated"] = float(any(s["over"] for s in parts))
    return f


def component(name: str) -> str:
    if name in FRAUD_BEHAVIOUR:
        return "behaviour"
    if name.startswith(("new_payee", "new_listed", "new_unlisted", "new_mcc")):
        return "payee"
    if name.startswith(("mandate", "payee_listed", "viol_")):
        return "mandate"
    if name.startswith(("intent", "has_intent")):
        return "intent"
    return "payment"
