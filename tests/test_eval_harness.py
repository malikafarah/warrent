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
        return {"leak": float(["human", "scripted_bot", "llm_agent"].index(rec.label.actor)), "n": noise(rec.session.session_id, "f")}, {"r": float(rec.label.fraud)}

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
        assert m["origin"] in ("real", "simulated") and m["id"].endswith(m["origin"])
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
    assert any("breaches were allowed" in w for w in bad["warnings"])


def test_cost_policies_and_honest_baseline():
    res = run()
    cost = res["tables"]["cost"]["simulated"]
    assert set(cost) >= {"allow_all", "round1_rule", "strong_rule", "action", "beats_strong_rule"}
    t = pd.DataFrame({"action": ["allow", "block"], "allow_all": ["allow"] * 2, "amount": [100.0, 200.0],
                      "fraud_true": [True, False]})
    assert M.cost_per_1000(t, "allow_all", brief_cost) == 1000 * (100 + 0) / 2
    assert M.cost_per_1000(t, "action", brief_cost) == 1000 * (100 + 500) / 2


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
    assert M.macro_f1(d) == pytest.approx((2 / 3 + 2 / 3) / 2)
