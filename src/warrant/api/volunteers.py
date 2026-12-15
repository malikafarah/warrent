"""Withdraw consent: python -m warrant.api.volunteers delete <pid>"""
import argparse
import re
import sys

from warrant.contract import ID

from .collect import group, locked, rewrite
from .config import Settings


def delete(pid: str, settings: Settings | None = None) -> int:
    path = (settings or Settings()).var_dir / "volunteers.jsonl"
    g = group(pid)
    with locked(path):
        return rewrite(path, lambda o: o["label"]["group"] != g)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m warrant.api.volunteers")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("delete", help="remove every stored session of a volunteer").add_argument("pid")
    args = p.parse_args(argv)
    if not re.fullmatch(ID, args.pid):
        print("invalid pid", file=sys.stderr)
        return 2
    print(f"removed {delete(args.pid)} session(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
