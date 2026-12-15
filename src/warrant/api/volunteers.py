"""Withdraw consent: python -m warrant.api.volunteers delete <pid>"""
import argparse
import re
import sys
import time

from warrant.contract import ID

from .collect import Collector, group, locked, rewrite
from .config import Settings
from .db import Database


def delete(pid: str, settings: Settings | None = None) -> dict[str, int]:
    """Remove a volunteer's sessions from every store and revoke the pid for sessions already open."""
    s = settings or Settings()
    col, g = Collector(s.var_dir, False), group(pid)
    with locked(col.volunteers):
        col.revoke(pid, time.time())
        gone = rewrite(col.volunteers, lambda o: o["label"]["group"] != g)
    data = s.data_dir / "sessions.jsonl"
    with locked(data):
        in_data = rewrite(data, lambda o: o["label"]["group"] != g)
    rows = Database(s.db_path).delete_volunteer(pid) if s.db_path.is_file() else 0
    return {"volunteers_jsonl": gone, "data_sessions": in_data, "decision_rows": rows}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m warrant.api.volunteers")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("delete", help="remove every stored session of a volunteer").add_argument("pid")
    args = p.parse_args(argv)
    if not re.fullmatch(ID, args.pid):
        print("invalid pid", file=sys.stderr)
        return 2
    r = delete(args.pid)
    print(f"removed {r['volunteers_jsonl']} from var/volunteers.jsonl, {r['data_sessions']} from "
          f"data/sessions.jsonl, {r['decision_rows']} decision row(s)")
    print("Models trained on this data still contain it: retrain them (python -m warrant.train).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
