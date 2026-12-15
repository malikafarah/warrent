import hashlib
import json

import pandas as pd
import pytest

from eval import leakage
from eval import metrics as M
from eval.frame import round1_rule, strong_rule
from eval.render import render
from eval.run import run_eval
from warrant.contract import Client, Decision, Event, Label, MandateResult, Profile, Reason, Record, Session

BRIEF = {"allow": (0, 1.0), "step_up": (20, 0.3), "hold": (150, 0.1), "block": (500, 0.0)}


def brief_cost(action, amount, fraud):
    fixed = BRIEF[action][0]
    if fraud:
        return {"allow": 1.0, "step_up": 0.3, "hold": 0.1, "block": 0.0}[action] * amount
    return float(fixed)


def noise(sid, salt=""):
    return int(hashlib.sha256((sid + salt).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


PROFILES = {"U1": Profile(user_id="U1", payees={"saved": "5411"}, history=[])}


def make_record(i, origin, actor, fraud, *, split, hard=0, assistive=False, source=None, attack=None,
                payee="saved", amount=1000.0, webdriver=False, group=None):
    sid = f"s{i}"
    ses = Session(session_id=sid, user_id="U1", client=Client(webdriver=webdriver),
                  events=[Event(ts=0, type="transaction", amount=amount, payee=payee)])
    lab = Label(actor=actor, fraud=fraud, source=source or {"human": "volunteer", "scripted_bot": "playwright",
                "llm_agent": "agent:alpha"}[actor], origin=origin, attack=attack, hard_mode=hard,
                group=group or f"{split}-{origin}-{actor}-{i % 5}", assistive=assistive, heldout=split == "heldout")
    return Record(session=ses, label=lab)


def dataset():
    recs, i = [], 0
    for origin in ("simulated", "volunteer", "browser"):
        for split in ("train", "test"):
            for actor in ("human", "scripted_bot", "llm_agent"):
                if origin == "volunteer" and actor != "human":
                    continue
                if origin == "browser" and actor == "human":
                    continue
                for k in range(12):
                    fraud = actor == "llm_agent" and k % 3 == 0
                    recs.append(make_record(i, origin, actor, fraud, split=split, hard=1 if k == 5 else 0,
                                            assistive=(actor == "human" and k < 2),
                                            payee="newp" if fraud else "saved", amount=9000.0 if fraud else 800.0,
                                            webdriver=actor == "scripted_bot"))
                    i += 1
    for k in range(6):
        recs.append(make_record(i, "simulated", "llm_agent", k % 2 == 0, split="heldout", source="agent:beta",
                                attack="drain" if k % 2 == 0 else None, payee="newp", amount=7000.0))
        i += 1
    return recs


def fake_split(records):
    tr = [r for r in records if r.label.group.startswith("train")]
    te = [r for r in records if r.label.group.startswith("test")]
    he = [r for r in records if r.label.heldout]
    return tr, te, he


class FakeScorer:
    """Truth plus noise: right 85% of the time. Breaches are held, unless `leak_breach` is set."""

    def __init__(self, truth, leak_breach=False):
        self.truth, self.leak_breach = truth, leak_breach
        self.ablated = []

    def score(self, session, now_s=None, *, ablate=()):
        self.ablated.append(ablate)
        lab = self.truth[session.session_id]
        sid = session.session_id
        wrong = noise(sid) > 0.85
        actor = "human" if (lab.actor != "human") == wrong else ("llm_agent" if lab.actor == "llm_agent" else "scripted_bot")
        p = min(1.0, max(0.0, (0.8 if lab.fraud else 0.1) + (0.1 if ablate else 0.0) + (noise(sid, "p") - 0.5) * 0.2))
        breach = lab.fraud
        action = "allow" if self.leak_breach and breach else ("hold" if p > 0.5 else "allow")
        return Decision(
            session_id=sid, actor=actor, class_probs={actor: 1.0}, unknown_automation=False, trust=int(100 * (1 - p)),
            fraud_p=p, action=action, amount=0.0,
            mandate=MandateResult(status="breach" if breach else "ok", payee_listed=not breach),
            reasons=[Reason(code="x", text="x")], would_pass=[], components={}, latency_ms=5.0 + noise(sid, "l") * 10)


def run(records=None, **kw):
    records = records or dataset()
    truth = {r.session.session_id: r.label for r in records}
    scorer = kw.pop("scorer", None) or FakeScorer(truth)

    def feature_fn(rec, dec):
        return {"leak": float(["human", "scripted_bot", "llm_agent"].index(rec.label.actor)), "n": noise(rec.session.session_id, "f"),
                "is_sim": float(rec.label.origin == "simulated")}, {"r": float(rec.label.fraud)}

    args = {"make_scorer": lambda d: scorer, "split_fn": fake_split, "cost_fn": brief_cost, "profiles": PROFILES,
            "model_dir": None, "feature_fn": feature_fn, "trainer": None, "n_boot": 10, "seed": 1}
    args.update(kw)
    return run_eval(records, **args)


def test_results_shape_and_origins_separate():
    res = run()
    assert {"generated_at", "dataset", "metrics", "tables"} <= set(res)
    ids = [m["id"] for m in res["metrics"]]
    assert len(ids) == len(set(ids))
    for m in res["metrics"]:
        assert {"id", "name", "value", "test_set", "baseline", "status"} <= set(m)
        assert m["status"] in ("measured", "not attempted")
        assert m["origin"] in ("real", "simulated", "pooled") and m["id"].endswith(m["origin"])
        assert m["origin"] != "pooled" or m["id"].startswith("leakage.")
        assert (m["value"] is None) == (m["status"] == "not attempted")
    json.dumps(res)
    real = {m["id"]: m for m in res["metrics"]}["actor.macro_f1.real"]
    assert "n=" in real["test_set"] and real["ci95"] is not None


def test_no_real_data_is_not_attempted():
    recs = [r for r in dataset() if r.label.origin == "simulated"]
    res = run(recs)
    real = [m for m in res["metrics"] if m["origin"] == "real" and not m["id"].startswith(("ablation", "leakage"))]
    assert real and all(m["status"] == "not attempted" for m in real)
    assert any("No real" in w for w in res["warnings"])
    assert "not attempted" in render(res)


def test_breach_allowed_is_reported_and_clean_run_is_zero():
    clean = {m["id"]: m for m in run()["metrics"]}
    assert clean["mandate.breaches_allowed.simulated"]["value"] == 0
    recs = dataset()
    truth = {r.session.session_id: r.label for r in recs}
    bad = run(recs, scorer=FakeScorer(truth, leak_breach=True))
    assert any("allowed or stepped up" in e for e in bad["errors"])


def test_cost_policies_and_honest_baseline():
    res = run()
    cost = res["tables"]["cost"]["simulated"]
    assert set(cost) >= {"allow_all", "round1_rule", "strong_rule", "action", "beats_strong_rule"}
    t = pd.DataFrame({"cost_action": [100.0, 500.0], "cost_allow_all": [100.0, 0.0]})
    assert M.cost_per_1000(t, "allow_all") == 1000 * 50
    assert M.cost_per_1000(t, "action") == 1000 * 300


def test_rules():
    assert round1_rule(True, 6000) == "hold" and round1_rule(True, 5000) == "allow" and round1_rule(False, 9e4) == "allow"
    assert strong_rule(False, "breach", True) == "block"
    assert strong_rule(True, "ok", False) == "block"
    assert strong_rule(True, "ok", True) == "allow"
    assert strong_rule(False, "none", False) == "allow"


def test_heldout_slices_and_split_audit():
    res = run()
    ids = {m["id"]: m for m in res["metrics"]}
    assert ids["actor.recall.agent.heldout_model.simulated"]["status"] == "measured"
    assert ids["fraud.roc_auc.heldout_attack.simulated"]["status"] == "measured"
    assert res["tables"]["split_audit"]["group_overlap"] == []
    assert res["tables"]["split_audit"]["unseen_sources"] == ["agent:beta"]


def test_leakage_warns_when_one_feature_solves_it():
    n = 200
    y = pd.Series(["human", "llm_agent"] * (n // 2))
    x = pd.DataFrame({"solve": [0.0, 1.0] * (n // 2), "noise": [noise(str(i)) for i in range(n)]})
    out = leakage.audit(x, y, x, y, task="actor", seed=0)
    assert out["warn"] and out["top"][0]["feature"] == "solve"
    out2 = leakage.audit(x, y.eq("llm_agent"), x, y.eq("llm_agent"), task="fraud", seed=0)
    assert out2["warn"]
    rand = leakage.audit(x[["noise"]], y, x[["noise"]].sample(frac=1, random_state=1).reset_index(drop=True), y,
                         task="actor", seed=0)
    assert not rand["warn"] or rand["top"][0]["score"] < 1


def test_leakage_in_run():
    res = run()
    assert res["tables"]["leakage"]["simulated"]["actor"]["warn"]
    assert any("Leakage" in w for w in res["warnings"])


def test_bootstrap_resamples_groups_and_is_seeded():
    d = pd.DataFrame({"group": ["a"] * 10 + ["b"] * 10 + ["c"] * 10, "v": [1.0] * 10 + [0.0] * 10 + [0.5] * 10})
    f = lambda x: float(x.v.mean())
    a = M.bootstrap_ci(d, f, "k", n_boot=200, seed=3)
    assert a == M.bootstrap_ci(d, f, "k", n_boot=200, seed=3)
    assert a[0] < 0.5 < a[1] and a[1] - a[0] > 0.3  # three groups: wide
    assert M.bootstrap_ci(d[d.group == "a"], f, "k", n_boot=50, seed=3) is None  # one group cannot be resampled


def test_ablation_falls_back_and_says_so():
    res = run()
    assert any("inference-only" in n for n in res["notes"])
    assert {"ablation.traps.actor.macro_f1.real", "ablation.fingerprint.cost.per_1000.simulated"} <= {
        m["id"] for m in res["metrics"]}


def test_ablation_retrained_uses_trainer(tmp_path):
    seen = []

    def trainer(train, out_dir, name):
        seen.append((name, len(train), all(r.label.group.startswith("train") for r in train)))
        return True

    res = run(trainer=trainer)
    assert [s[0] for s in seen] == ["traps", "mandate", "payee_fit", "fingerprint"]
    assert all(s[2] for s in seen), "ablations must train on the train split only"
    assert not any("inference-only" in n for n in res["notes"])


def test_deterministic_and_render(tmp_path):
    a, b = run(), run()
    assert a["metrics"] == b["metrics"]
    md = render(a)
    assert "Headline: real sessions" in md and "Beats the strong rule" in md and "| Metric |" in md


def test_macro_f1_and_recall():
    d = pd.DataFrame({"actor_true": ["human", "human", "llm_agent"], "actor_pred": ["human", "llm_agent", "llm_agent"]})
    assert M.recall(d, "human") == 0.5 and M.recall(d, "scripted_bot") is None
    assert M.macro_f1(d) is None  # scripted_bot is absent
    d3 = pd.DataFrame({"actor_true": ["human", "human", "llm_agent", "scripted_bot"],
                       "actor_pred": ["human", "llm_agent", "llm_agent", "scripted_bot"]})
    assert M.macro_f1(d3) == pytest.approx((2 / 3 + 2 / 3 + 1) / 3)


# ---- review fixes ----

def multi_record(i, amounts, *, fraud, mandate=None, origin="simulated"):
    evs = [Event(ts=k, type="transaction", amount=a, payee="newp") for k, a in enumerate(amounts)]
    ses = Session(session_id=f"m{i}", user_id="U1", mandate=mandate, events=evs)
    lab = Label(actor="llm_agent", fraud=fraud, source="agent:alpha", origin=origin, group=f"test-m{i}")
    return Record(session=ses, label=lab)


class SeqScorer:
    """Action depends on how many payments the session holds so far."""

    def __init__(self, plan, ledger=None):
        self.plan = plan
        if ledger is not None:
            self.ledger = ledger
        self.seen = []

    def score(self, session, now_s=None, *, ablate=()):
        n = len(session.payments())
        self.seen.append((session.session_id, n, getattr(getattr(self, "ledger", None), "rows", None) and len(self.ledger.rows)))
        action = self.plan[min(n, len(self.plan)) - 1] if n else "allow"
        return Decision(session_id=session.session_id, actor="llm_agent", class_probs={"llm_agent": 1.0},
                        unknown_automation=False, trust=50, fraud_p=0.5, action=action, amount=0.0,
                        mandate=MandateResult(), reasons=[Reason(code="x", text="x")], would_pass=[],
                        components={}, latency_ms=1.0)


def replay_frame(recs, scorer):
    from eval.frame import build_frame
    from eval.replay import replay_all
    items = [("test", r) for r in recs]
    rps = replay_all(scorer, items, lambda r: 1.0)
    return build_frame([(s, r, rp) for (s, r), rp in zip(items, rps, strict=True)], PROFILES, set(), set(), brief_cost)


def test_replay_stops_after_hold_and_charges_own_payment():
    fr = replay_frame([multi_record(1, [1000, 2000, 4000], fraud=True)], SeqScorer(["allow", "hold", "allow"]))
    row = fr.iloc[0]
    assert row.payments_reached == 2 and row.action == "hold"
    assert row.cost_action == pytest.approx(1.0 * 1000 + 0.1 * 2000)  # third payment never made
    assert row.cost_allow_all == pytest.approx(7000)
    assert row.round1_rule == "allow"  # no payment is over Rs 5,000


def test_replay_round1_rule_per_payment_and_honest_friction_once():
    fr = replay_frame([multi_record(1, [1000, 6000, 9000], fraud=True)], SeqScorer(["allow"] * 3))
    row = fr.iloc[0]
    assert row.round1_rule == "hold" and row.payments_reached == 3
    assert row.cost_round1_rule == pytest.approx(1000 + 0.1 * 6000)  # held at payment 2, own amount
    fr = replay_frame([multi_record(2, [100, 100, 100], fraud=False)], SeqScorer(["step_up", "step_up", "hold"]))
    row = fr.iloc[0]
    assert row.action == "hold" and row.cost_action == 150.0  # one charge, most severe action


def test_replay_ledger_counts_paid_payments_once():
    import jwt

    from warrant.mandate import MemoryLedger
    token = jwt.encode({"jti": "j1"}, "k" * 32, algorithm="HS256")
    ledger = MemoryLedger()
    sc = SeqScorer(["allow", "allow", "hold"], ledger)
    replay_frame([multi_record(1, [10, 10, 10], fraud=False, mandate=token)], sc)
    assert ledger.count("j1", 0) == 0, "the live ledger is restored after the replay"
    from eval.replay import replay_all
    inner = MemoryLedger()
    seen = []

    class Spy(SeqScorer):
        def score(self, session, now_s=None, *, ablate=()):
            seen.append(self.ledger.count("j1", 0))
            return super().score(session, now_s, ablate=ablate)

    spy = Spy(["allow", "allow", "hold"], inner)
    recs = [multi_record(1, [10, 10, 10], fraud=False, mandate=token), multi_record(2, [10], fraud=False, mandate=token)]
    replay_all(spy, [("test", r) for r in recs], lambda r: 1.0)
    # session 1: four scorings (whole + 3 prefixes) see 0 recorded; it paid 2 payments; session 2 sees 2
    assert seen[:4] == [0, 0, 0, 0] and seen[4:] == [2, 2]


def test_macro_f1_needs_all_three_classes_and_recall_still_shows():
    recs = [r for r in dataset() if r.label.actor != "llm_agent" or r.label.origin == "simulated"]
    res = run(recs)
    ids = {m["id"]: m for m in res["metrics"]}
    assert ids["actor.macro_f1.real"]["status"] == "not attempted"
    assert "missing llm_agent" in ids["actor.macro_f1.real"]["test_set"]
    assert ids["actor.recall.human.real"]["status"] == "measured"
    assert ids["actor.macro_f1.heldout_model.real"]["status"] == "not attempted"
    assert ids["actor.macro_f1.simulated"]["status"] == "measured"


def test_simulated_humans_never_fill_real_rows():
    recs = [r for r in dataset() if r.label.origin != "volunteer"]  # real has no humans; simulated does
    res = run(recs)
    ids = {m["id"]: m for m in res["metrics"]}
    assert ids["actor.macro_f1.real"]["status"] == "not attempted"
    assert ids["actor.recall.human.real"]["status"] == "not attempted"
    assert ids["actor.macro_f1.simulated"]["status"] == "measured"
    from eval.rows import metric_rows
    from eval.specs import build_specs
    fr = replay_frame([multi_record(1, [10], fraud=False)], SeqScorer(["allow"]))
    fr["og"] = "simulated"
    with pytest.raises(AssertionError):  # a slice that mixed origins is refused
        import eval.specs as sp
        spec = sp.Spec("x", "x", lambda d: pd.concat([d, d.assign(og="real")]), "x", lambda d: 1.0)
        metric_rows(fr, [spec] + build_specs()[:0], n_boot=0, seed=0)


def test_pooled_actor_and_origin_leakage_warn():
    res = run()
    pooled = res["tables"]["leakage"]["pooled"]
    assert pooled["actor"]["warn"]
    assert pooled["origin_human"]["warn"]  # is_sim alone separates simulated humans from volunteers
    assert pooled["origin"]["top"][0]["feature"] == "is_sim"
    assert any("tells simulated sessions from real ones" in w for w in res["warnings"])
    assert "leakage.origin_human.best_single_feature.pooled" in {m["id"] for m in res["metrics"]}


def test_fraud_auc_without_payee_breach_drops_breach_sessions():
    from eval.specs import build_specs
    spec = next(s for s in build_specs() if s.id == "fraud.roc_auc.no_payee_breach")
    df = pd.DataFrame({"split": ["test"] * 4, "group": list("abcd"), "fraud_true": [True, True, False, False],
                       "payee_breach": [True, False, False, False], "fraud_p": [.9, .8, .1, .2],
                       "rule_score": [1.0, 0.0, 0.0, 0.0]})
    sub = spec.slice(df)
    assert list(sub.group) == ["b", "c", "d"] and spec.fn(sub) == 1.0
    assert spec.baseline(sub, df) == 0.5  # the rule no longer ranks anything


def test_split_overlap_rules():
    from eval.run import split_audit

    def rec(i, g):
        return make_record(i, "simulated", "human", False, split="x", group=g)

    sa = split_audit([rec(1, "a"), rec(2, "b")], [rec(3, "b")], [rec(4, "a"), rec(5, "c")], set(), set())
    assert sa["group_overlap"] == ["b"] and sa["heldout_train_overlap"] == ["a"] and sa["test_heldout_overlap"] == []
    sa = split_audit([rec(1, "a")], [rec(3, "c")], [rec(4, "c")], set(), set())
    assert sa["test_heldout_overlap"] == ["c"]


def test_overlap_is_an_error_in_the_run():
    recs = dataset()
    shared = next(r for r in recs if r.label.group.startswith("test"))
    recs.append(make_record(9999, "simulated", "human", False, split="train", group=shared.label.group))
    res = run(recs, split_fn=lambda rs: (
        [r for r in rs if r.session.session_id == "s9999" or r.label.group.startswith("train")],
        [r for r in rs if r.label.group.startswith("test") and r.session.session_id != "s9999"],
        [r for r in rs if r.label.heldout]))
    assert any("both train and test" in e for e in res["errors"])
    assert "## Errors" in render(res)
