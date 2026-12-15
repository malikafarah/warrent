"""Turn specs into metric rows: value, interval, test set with its size, baseline, status."""
import pandas as pd

from eval import metrics as M
from eval.specs import Spec

ORIGINS = ("real", "simulated")


def metric_rows(frame: pd.DataFrame, specs: list[Spec], *, n_boot: int, seed: int,
                ids: tuple[str, ...] | None = None) -> list[dict]:
    rows = []
    for og in ORIGINS:
        dog = frame[frame.og == og]
        for s in specs:
            if ids is not None and s.id not in ids:
                continue
            sub = s.slice(dog)
            assert sub.empty or (sub.og == og).all(), "a row mixed origins"
            n, g = len(sub), int(sub.group.nunique()) if len(sub) else 0
            value = s.fn(sub) if n else None
            base = s.baseline(sub, dog) if (s.baseline and n) else None
            if value is None:
                if n == 0:
                    test_set = f"{og}: {s.desc}: no sessions"
                elif s.id.startswith("actor.macro_f1"):
                    test_set = f"{og}: {s.desc}: n={n}; macro-F1 needs all three classes, missing {', '.join(M.missing_classes(sub))}"
                else:
                    test_set = f"{og}: {s.desc}: n={n}, one class only"
                rows.append(_row(s, og, None, test_set, base, "not attempted", n, g, None))
                continue
            ci = M.bootstrap_ci(sub, s.fn, f"{og}/{s.id}", n_boot=n_boot, seed=seed) if s.ci else None
            rows.append(_row(s, og, value, f"{og}: {s.desc}: n={n}, {g} groups", base, "measured", n, g, ci))
    return rows


def _row(s: Spec, og: str, value, test_set: str, base, status: str, n: int, g: int, ci) -> dict:
    return {"id": f"{s.id}.{og}", "name": s.name, "value": value, "test_set": test_set, "baseline": base,
            "baseline_name": s.baseline_name, "status": status, "origin": og, "n": n, "groups": g,
            "ci95": list(ci) if ci else None}
