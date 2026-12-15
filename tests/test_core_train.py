import json

import pytest
from test_core_support import PROFILES, make_records

from warrant import train
from warrant.mandate import KeyStore


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    d = tmp_path_factory.mktemp("train")
    keys = KeyStore(d / "keys")
    recs = make_records(keys, 240, seed=3)
    return d, keys, recs


def test_split_is_grouped_and_heldout_is_separate(env):
    _, _, recs = env
    tr, te, he = train.split(recs)
    g = lambda rs: {r.label.group for r in rs}
    assert g(tr).isdisjoint(g(te)) and g(tr).isdisjoint(g(he)) and g(te).isdisjoint(g(he))
    assert len(tr) + len(te) + len(he) == len(recs)
    assert he and all(r.label.heldout for r in recs if r in he)
    assert not any(r.label.heldout for r in tr + te)


def test_a_group_with_one_heldout_record_is_all_heldout(env):
    _, _, recs = env
    r0 = recs[0]
    marked = [r.model_copy(deep=True) for r in recs]
    marked[0].label.heldout = True
    _, _, he = train.split(marked)
    assert {r.label.group for r in he} >= {r0.label.group}
    tr, te, _ = train.split(marked)
    assert r0.label.group not in {r.label.group for r in tr + te}


def test_split_is_deterministic(env):
    _, _, recs = env
    a = [r.session.session_id for r in train.split(recs)[1]]
    assert a == [r.session.session_id for r in train.split(recs)[1]]


def test_main_writes_models_and_never_trains_on_heldout(env, tmp_path, monkeypatch):
    d, _keys, recs = env
    data = tmp_path / "sessions.jsonl"
    data.write_text("\n".join(r.model_dump_json() for r in recs) + "\n")
    seen = []
    real = train.fit
    monkeypatch.setattr(train, "fit", lambda rs, *a, **k: (seen.extend(rs), real(rs, *a, **k))[1])
    out = tmp_path / "models"
    train.main(["--data", str(data), "--out", str(out), "--keys", str(d / "keys")])
    assert seen and not any(r.label.heldout for r in seen)
    held_groups = {r.label.group for r in recs if r.label.heldout}
    assert not {r.label.group for r in seen} & held_groups
    meta = json.loads((out / "meta.json").read_text())
    assert meta["counts"]["heldout"] > 0 and meta["classes"] == ["human", "scripted_bot", "llm_agent"]
    split = json.loads((out / "split.json").read_text())
    assert set(split["heldout"]).isdisjoint(split["train"])
    assert (out / "actor.txt").is_file() and (out / "fraud_0.txt").is_file()


def test_fit_needs_both_fraud_classes(env):
    _, keys, recs = env
    only = [r for r in recs if not r.label.fraud][:40]
    with pytest.raises(ValueError):
        train.fit(only, PROFILES, keys)


def test_actor_model_uses_many_features(env):
    _, keys, recs = env
    tr, _, _ = train.split(recs)
    b = train.fit(tr, PROFILES, keys)
    used = sum(1 for g in b["actor"].feature_importance("gain") if g > 0)
    assert used >= 8
    assert max(b["actor"].feature_importance("gain")) < 0.8 * sum(b["actor"].feature_importance("gain"))
