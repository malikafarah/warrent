"""Step 4 - feature extraction (~50 numbers per session).

Raw keystrokes and mouse paths are reduced to summary numbers here; nothing raw
is kept after this (DPDP Act commitment). Designed to be cheap: one pass over events.
"""
import math
from collections import Counter

import numpy as np

COMMON = {"th", "he", "in", "er", "an", "re", "on", "at", "en", "nd", "ti", "es", "or", "te"}
PAGES = ["/login", "/home", "/notice/A", "/notice/B", "/offers", "/statements", "/profile",
         "/transfer", "/payees/add", "/confirm"]


def _stats(a, prefix):
    a = np.asarray(a, float)
    if a.size == 0:
        return {f"{prefix}_mean": -1.0, f"{prefix}_std": -1.0, f"{prefix}_cv": -1.0}
    m, s = float(a.mean()), float(a.std())
    return {f"{prefix}_mean": m, f"{prefix}_std": s, f"{prefix}_cv": s / m if m > 0 else 0.0}


def _entropy(a, bins=10):
    a = np.asarray(a, float)
    if a.size < 3:
        return -1.0
    h, _ = np.histogram(a, bins=bins)
    p = h[h > 0] / h.sum()
    return float(-(p * np.log2(p)).sum())


def extract(session, mandate_result=None, intent_fit=None, users=None):
    ev = session.events
    f = {}
    T = ev[-1].t if ev else 0.0
    f["duration_s"] = T
    f["n_events"] = len(ev)

    # ---------------- keyboard ----------------
    downs = [e for e in ev if e.type == "keydown"]
    ups = {}
    holds, flights, fast_fl, slow_fl = [], [], [], []
    pending = {}
    for e in ev:
        if e.type == "keydown":
            pending[(e.field, e.key)] = e.t
        elif e.type == "keyup" and (e.field, e.key) in pending:
            holds.append(e.t - pending.pop((e.field, e.key)))
    prev = None
    for e in downs:
        if prev is not None and prev.field == e.field:
            fl = e.t - prev.t
            flights.append(fl)
            if prev.key and e.key and len(prev.key) == 1 and len(e.key) == 1:
                (fast_fl if (prev.key + e.key).lower() in COMMON else slow_fl).append(fl)
        prev = e
    f["n_keys"] = len(downs)
    f.update(_stats(holds, "hold"))
    f.update(_stats(flights, "flight"))
    f["flight_entropy"] = _entropy(flights)
    f["hold_zero_share"] = float(np.mean(np.asarray(holds) < 0.005)) if holds else -1.0
    # humans type common bigrams faster; i.i.d.-sampled "human-like" typing does not
    f["bigram_speedup"] = (float(np.median(slow_fl) - np.median(fast_fl))
                           if len(fast_fl) >= 2 and len(slow_fl) >= 2 else -1.0)
    f["backspace_rate"] = sum(e.key == "Backspace" for e in downs) / max(1, len(downs))
    # 136M-keystrokes norms: typical inter-key interval ~ 0.12-0.30 s
    f["flight_human_z"] = (abs(math.log(np.median(flights)) - math.log(0.19)) / 0.5) if flights else -1.0

    # ---------------- forms ----------------
    inputs = [e for e in ev if e.type == "input"]
    pastes = [e for e in ev if e.type == "paste"]
    typed_fields = {e.field for e in downs}
    filled = {e.field for e in inputs} | {e.field for e in pastes}
    f["n_fields"] = len(typed_fields | filled)
    f["instant_fill_share"] = len({e.field for e in inputs} - typed_fields) / max(1, f["n_fields"])
    f["paste_share"] = len({e.field for e in pastes}) / max(1, f["n_fields"])
    f["chars_per_key"] = sum((e.value_len or 0) for e in inputs + pastes) / max(1, len(downs) + 1)

    # ---------------- mouse ----------------
    moves = [e for e in ev if e.type == "mousemove"]
    clicks = [e for e in ev if e.type == "click"]
    f["n_moves"] = len(moves)
    f["n_clicks"] = len(clicks)
    f["moves_per_click"] = len(moves) / max(1, len(clicks))
    teleports, straightness, speeds, jerk = 0, [], [], []
    mi = 0
    for c in clicks:
        while mi < len(moves) and moves[mi].t <= c.t:
            mi += 1
        path = [m for m in moves[max(0, mi - 200):mi] if c.t - m.t <= 1.5]
        if len(path) < 3:
            teleports += 1
            continue
        xs, ys, ts = (np.array([m.x for m in path]), np.array([m.y for m in path]),
                      np.array([m.t for m in path]))
        seg = np.hypot(np.diff(xs), np.diff(ys))
        L = seg.sum()
        D = math.hypot(xs[-1] - xs[0], ys[-1] - ys[0])
        straightness.append(D / L if L > 0 else 1.0)
        dt = np.diff(ts)
        dt[dt <= 0] = 1e-3
        v = seg / dt
        speeds.append(v.mean())
        if v.size > 2:
            jerk.append(float(np.std(np.diff(v)) / (v.mean() + 1e-6)))
    f["teleport_click_share"] = teleports / max(1, len(clicks)) if clicks else -1.0
    f["path_straightness"] = float(np.mean(straightness)) if straightness else -1.0
    f["mouse_speed"] = float(np.mean(speeds)) if speeds else -1.0
    f["mouse_jerk"] = float(np.mean(jerk)) if jerk else -1.0
    mdt = np.diff([m.t for m in moves]) if len(moves) > 2 else np.array([])
    f["move_interval_cv"] = float(mdt.std() / mdt.mean()) if mdt.size and mdt.mean() > 0 else -1.0

    # ---------------- navigation / timing ----------------
    pages = [e for e in ev if e.type == "page"]
    f["n_pages"] = len(pages)
    dwell = np.diff([p.t for p in pages] + [T]) if pages else np.array([])
    f.update(_stats(dwell, "dwell"))
    f["dwell_entropy"] = _entropy(dwell, 6)
    f["deep_link"] = float(bool(pages) and "/home" not in [p.path for p in pages])
    f["explored"] = float(any(p.path in ("/offers", "/statements", "/profile") for p in pages))
    f["to_first_payment_s"] = next((e.t for e in ev if e.type == "payment"), T)
    gaps = np.diff([e.t for e in ev]) if len(ev) > 1 else np.array([0.0])
    f["max_idle_s"] = float(gaps.max())
    f["long_pause_share"] = float(np.mean(gaps > 2.0))

    # ---------------- active probes ----------------
    probes = {e.variant: e.amount for e in ev if e.type == "probe"}
    f["probe_ratio"] = (probes["B"] / probes["A"]) if probes.get("A") and "B" in probes else -1.0
    f["canary_hit"] = float(any(e.type == "canary" for e in ev))

    # ---------------- fingerprint / identity ----------------
    fp = session.fingerprint
    f["fp_webdriver"] = float(fp.webdriver)
    f["fp_headless_ua"] = float("headless" in fp.ua.lower())
    f["fp_plugins"] = fp.plugins
    f["fp_languages"] = fp.languages
    f["fp_default_viewport"] = float(list(fp.screen) in ([1280, 720], [800, 600]))
    f["fp_tz_utc"] = float(fp.tz == "UTC")
    f["signed_request"] = float("Signature" in session.headers)
    f["has_mandate"] = float(session.mandate is not None)

    # ---------------- payment ----------------
    pays = session.payments()
    f["n_payments"] = len(pays)
    amt = pays[-1].amount if pays else 0.0
    f["amount_log"] = math.log1p(amt or 0)
    f["amount_total_log"] = math.log1p(sum(p.amount or 0 for p in pays))
    f["payment_rate_per_h"] = len(pays) / max(T / 3600, 1 / 60) if pays else 0.0
    if users is not None and pays:
        hist = users.get(session.user_id, {}).get("history", [])
        known = {h["payee"] for h in hist}
        med = float(np.median([h["amount"] for h in hist])) if hist else 1.0
        f["new_payee"] = float(pays[-1].payee not in known)
        f["amount_vs_median"] = (amt or 0) / max(1.0, med)
        f["mcc_seen"] = float(pays[-1].mcc in {h["mcc"] for h in hist})
    else:
        f["new_payee"], f["amount_vs_median"], f["mcc_seen"] = -1.0, -1.0, -1.0

    # ---------------- intent-fit and mandate (shared with the fraud model) ----------------
    if intent_fit is not None and pays:
        llr, parts = intent_fit.score(session.user_id, session.stated_intent or "", pays[-1].payee,
                                      pays[-1].mcc, pays[-1].amount or 0)
        f["intent_llr"], f["intent_payee"], f["intent_mcc"], f["intent_amount"] = (
            llr, parts["payee"], parts["mcc"], parts["amount"])
    else:
        f["intent_llr"] = f["intent_payee"] = f["intent_mcc"] = f["intent_amount"] = 0.0
    if mandate_result is not None:
        claims, reasons, _ = mandate_result
        f["mandate_breach"] = float(bool(reasons))
        f["mandate_cap_use"] = (amt or 0) / claims["max_amount"] if claims else -1.0
    else:
        f["mandate_breach"], f["mandate_cap_use"] = 0.0, -1.0
    return f


# features whose names/groups are used for SHAP "5 components"
GROUPS = {
    "typing": ("hold_", "flight", "bigram", "backspace", "n_keys", "instant_fill", "paste", "chars_per_key", "n_fields"),
    "mouse": ("mouse", "teleport", "path_", "moves_per", "n_moves", "n_clicks", "move_interval"),
    "navigation": ("dwell", "deep_link", "explored", "n_pages", "to_first", "max_idle", "long_pause",
                   "duration", "n_events", "probe", "canary"),
    "identity": ("fp_", "signed", "has_mandate"),
    "payment": ("amount", "n_payments", "payment_rate", "new_payee", "mcc_seen", "intent", "mandate"),
}


def group_of(name):
    for g, prefixes in GROUPS.items():
        if name.startswith(prefixes):
            return g
    return "navigation"
