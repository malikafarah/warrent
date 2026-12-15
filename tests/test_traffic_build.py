"""build.py: merging, rejects with reasons, dedup, mandate stripping, minimums, public keys only."""
import base64
import json

from traffic import build
from traffic.build import build as run_build


def rec(sid, *, origin="browser", actor="scripted_bot", fraud=False, source="http", group="g", mandate=None,
        events=None, hard=0, extra=None):
    ev = events or [{"ts": 1, "type": "page_view", "path": "/bank"},
                    {"ts": 2 + sum(map(ord, sid)), "type": "transaction", "payee": "P", "amount": 5.0}]
    r = {"session": {"session_id": sid, "user_id": "U0001", "events": ev, "mandate": mandate},
         "label": {"actor": actor, "fraud": fraud, "source": source, "origin": origin, "group": group,
                   "hard_mode": hard}}
    if extra:
        r["session"].update(extra)
    return r


def jwt(payload):
    seg = lambda o: base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip("=")
    return f"{seg({'alg': 'EdDSA'})}.{seg(payload)}.sig"


def write(path, rows, wrap=False):
    path.write_text("".join(json.dumps({"job_id": r["session"]["session_id"], "record": r} if wrap else r) + "\n"
                            for r in rows) + "garbage{\n")


def test_merge_reject_dedup_and_counts(tmp_path):
    vol = tmp_path / "v.jsonl"
    brw = tmp_path / "b.jsonl"
    sim = tmp_path / "s.jsonl"
    write(vol, [rec("v1", origin="volunteer", actor="human", source="volunteer", group="volunteer-a"),
                rec("v2", origin="volunteer", actor="human", source="volunteer", fraud=True)])
    write(brw, [rec("b1"), rec("b1"),  # same session id twice
                rec("b2", events=rec("b1")["session"]["events"]),  # same events, new id
                rec("b3", actor="llm_agent", source="http"),  # llm agent without a model
                rec("b4", actor="human"),  # a browser run cannot be human
                rec("b5", actor="llm_agent", source="agent:m", fraud=True, hard=2,
                    events=[{"ts": 5, "type": "transaction", "payee": "X", "amount": 9.0}]),
                rec("b6", mandate=jwt({"sub": "U0001", "d": "PRIVATE"}),
                    events=[{"ts": 9, "type": "transaction", "payee": "Q", "amount": 1.0}],
                    extra={"private_key": "zzz"})], wrap=True)
    write(sim, [rec("s1", origin="simulated", actor="human", source="simulated", group="sim-p1"),
                rec("s2", origin="simulated", actor="scripted_bot", source="simulated")], wrap=True)
    out = tmp_path / "data" / "sessions.jsonl"
    s = run_build(vol, brw, sim, out, tmp_path / "data" / "rejected.jsonl")
    assert s["total"] == 5 and s["by_origin"] == {"volunteer": 1, "browser": 3, "simulated": 1}
    assert s["rejected"]["duplicate_session_id"] == 1 and s["rejected"]["duplicate_events"] == 1
    assert s["rejected"]["llm_agent_without_model"] == 1 and s["rejected"]["browser_origin_cannot_be_human"] == 1
    assert s["rejected"]["simulated_may_only_be_human"] == 1
    assert s["rejected"]["volunteer_must_be_legitimate_human"] == 1 and s["rejected"]["bad_json"] == 3
    assert s["stripped"]["mandate_private_material"] == 1 and s["stripped"]["extra_fields"] == 1
    lines = [json.loads(ln) for ln in out.read_text().splitlines()]
    assert all(set(ln) == {"session", "label"} for ln in lines)
    b6 = next(ln for ln in lines if ln["session"]["session_id"] == "b6")
    assert b6["session"]["mandate"] is None and "private_key" not in b6["session"]
    assert not s["meets_total_on_real_data"] and not s["meets_human_on_real_data"]
    assert s["real_total"] == 4 and s["real_human"] == 1  # simulated never counts


def test_minimums_use_real_data_only(tmp_path):
    vol = tmp_path / "v.jsonl"
    write(vol, [rec(f"v{i}", origin="volunteer", actor="human", source="volunteer", group=f"volunteer-{i}",
                    events=[{"ts": i + 1, "type": "page_view"}]) for i in range(50)])
    sim = tmp_path / "s.jsonl"
    write(sim, [rec(f"s{i}", origin="simulated", actor="human", source="simulated", group="sim-p",
                    events=[{"ts": i + 1, "type": "click", "x": i}]) for i in range(2000)], wrap=True)
    s = run_build(vol, tmp_path / "none.jsonl", sim, tmp_path / "o.jsonl", tmp_path / "r.jsonl")
    assert s["meets_human_on_real_data"] and not s["meets_total_on_real_data"] and s["total"] == 2050


def test_only_public_keys_are_copied(tmp_path):
    keys = tmp_path / "keys"
    keys.mkdir()
    for uid in ("U0001", "U0002"):
        (keys / f"{uid}.pem").write_text("-----BEGIN PRIVATE KEY-----secret")
        (keys / f"{uid}.pub").write_text("-----BEGIN PUBLIC KEY-----pub")
    brw = tmp_path / "b.jsonl"
    write(brw, [rec("b1")], wrap=True)  # customer U0001 only
    out = tmp_path / "data" / "sessions.jsonl"
    s = run_build(tmp_path / "none", brw, None, out, tmp_path / "r.jsonl", keys_dir=keys)
    copied = sorted(p.name for p in (tmp_path / "data" / "keys").iterdir())
    assert copied == ["U0001.pub"] and s["keys_copied"] == 1
    assert not list((tmp_path / "data" / "keys").glob("*.pem"))
    assert "secret" not in "".join(p.read_text() for p in (tmp_path / "data" / "keys").iterdir())
    assert build.copy_public_keys(keys, tmp_path / "d2", {"../etc", "U0002"}) == 1
