"""The tooling against the real API and the built web page, on a private port with a temporary var dir.
Skipped when web/dist is not built or the API cannot start. Uses no model: the agent is a scripted fake."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

pytest.importorskip("playwright")

from traffic import bots, demo
from traffic.common import Pay, Plan, register_agent, signer

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def real(tmp_path_factory):
    if not (ROOT / "web" / "dist" / "index.html").exists():
        pytest.skip("web/dist is not built")
    var = tmp_path_factory.mktemp("realvar")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "WARRANT_VAR_DIR": str(var), "WARRANT_COLLECT": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "warrant.api.main:app", "--port", str(port)],
                            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(80):
            try:
                if httpx.get(f"{base}/api/health", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.5)
        else:
            pytest.skip("the API did not start")
        yield base, var
    finally:
        proc.terminate()
        proc.wait(10)


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(bots, "SCALE", 0.0)


def plan(uid="U0005"):
    from traffic.collect import _profiles
    prof = _profiles(allow_stub=False)[uid]
    saved = next(iter(prof.payees))
    pays = [Pay(saved, 150.0), Pay("ext-0000cafe", 75.5, True)]
    return Plan("real1", uid, "legit", pays, [p.payee for p in pays], task="x", intent="pay",
                mandate={"user_id": uid, "max_amount": 900.0, "payees": [p.payee for p in pays], "mccs": ["5411"],
                         "max_txn": 5, "window_s": 86400, "ttl_s": 3600})


@pytest.mark.parametrize("name", ["pw-fill-js", "http-httpx", "sel-sendkeys"])
def test_bots_against_the_real_bank(real, name):
    if name.startswith("sel"):
        pytest.importorskip("selenium")
    base, var = real
    res = bots.run_bot(plan(), bots.CONFIGS[name], base=base, var_dir=var)
    ev = res["session"]["events"]
    assert [e["payee"] for e in ev if e["type"] == "transaction"] == res["paid"] and len(res["paid"]) == 2
    assert res["session"]["mandate"] and res["events_from"] == "bank_log"
    assert all(e.get("key") in {None, "char", "*", "Enter", "Tab", "Backspace", "Shift"} for e in ev)


def test_signed_requests_verify_on_the_real_bank(real):
    base, var = real
    register_agent(var, "real-agent")
    ok = bots.run_bot(plan(), bots.CONFIGS["http-httpx"], base=base, var_dir=var, sign=signer(var, "real-agent"))
    bad = bots.run_bot(plan(), bots.CONFIGS["http-httpx"], base=base, var_dir=var,
                       sign=signer(var, "real-agent", forged=True))
    assert ok["session"]["signature"]["verified"] and ok["session"]["signature"]["agent"] == "real-agent"
    assert bad["session"]["signature"]["present"] and not bad["session"]["signature"]["verified"]


def test_demo_stand_in_runs_both_lanes(real, capsys):
    base, var = real
    assert demo.main(["--scripted", "--base", base, "--var-dir", str(var)]) == 0
    out = capsys.readouterr().out
    assert "scripted stand-in" in out and "tried to pay the attacker's payee" in out and "tried to pay the intended payee" in out
