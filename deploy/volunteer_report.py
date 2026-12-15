"""Read-only triage of var/volunteers.jsonl before the data is used: spot junk sessions.

  python deploy/volunteer_report.py /var/lib/warrant/volunteer/volunteers.jsonl [--min-events 15]

Prints one line per volunteer id and a list of sessions worth a look. It deletes nothing. To remove a person's
sessions use: python -m warrant.api.volunteers delete <pid>. Typed text is never stored, so nothing private shows.
"""
import argparse
import collections
import hashlib
import json
import pathlib
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--min-events", type=int, default=15)
    a = ap.parse_args()
    groups: dict[str, list[dict]] = collections.defaultdict(list)
    shapes: dict[str, list[str]] = collections.defaultdict(list)
    lines = pathlib.Path(a.path).read_text(encoding="utf-8").splitlines()
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
            s = rec["session"]
            ev = s.get("events", [])
            ts = [e["ts"] for e in ev if "ts" in e]
            kinds = [e.get("type") for e in ev]
            info = {"line": n, "sid": s["session_id"], "events": len(ev), "span_s": (max(ts) - min(ts)) if ts else 0.0,
                    "paid": "transaction" in kinds}
            shape = hashlib.sha256(json.dumps([(e.get("type"), round(e.get("ts", 0), 1)) for e in ev]).encode()).hexdigest()
        except (KeyError, ValueError, TypeError) as e:
            print(f"line {n}: unreadable ({e.__class__.__name__})", file=sys.stderr)
            continue
        g = rec.get("label", {}).get("group", "?")
        groups[g].append(info)
        shapes[shape].append(g + ":" + info["sid"])
    print(f"{len(groups)} volunteer ids, {sum(len(v) for v in groups.values())} sessions")
    for g, rows in sorted(groups.items()):
        print(f"{g}: {len(rows)} sessions, {sum(r['paid'] for r in rows)} with a payment, "
              f"median events {sorted(r['events'] for r in rows)[len(rows) // 2]}")
    print("\nlook at these:")
    for g, rows in sorted(groups.items()):
        for r in rows:
            why = []
            if r["events"] < a.min_events:
                why.append(f"only {r['events']} events")
            if not r["paid"]:
                why.append("no payment")
            if r["span_s"] < 5:
                why.append(f"lasted {r['span_s']:.1f}s")
            if why:
                print(f"  {g} {r['sid']} (line {r['line']}): {', '.join(why)}")
    for ids in shapes.values():
        if len(ids) > 1:
            print("  identical event timing: " + ", ".join(ids))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
