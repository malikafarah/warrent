"""Write RESULTS.md from the results dict. Real origin first; simulated is never merged into it."""


def _fmt(id_: str, v) -> str:
    if v is None:
        return "-"
    if id_.startswith("cost.") or (id_.startswith("ablation.") and ".cost.per_1000" in id_):
        return f"Rs {v:,.0f}"
    if id_.startswith("latency."):
        return f"{v:.1f} ms"
    if id_.startswith("mandate.breaches"):
        return f"{int(v)}"
    return f"{v:.3f}"


def _cell(r: dict) -> str:
    if r["status"] != "measured":
        return "not attempted"
    s = _fmt(r["id"], r["value"])
    if r.get("ci95"):
        s += f" [{_fmt(r['id'], r['ci95'][0])}, {_fmt(r['id'], r['ci95'][1])}]"
    return s


def _base(r: dict) -> str:
    if r.get("baseline") is None:
        return "-"
    return f"{_fmt(r['id'], r['baseline'])} ({r['baseline_name']})" if r.get("baseline_name") else _fmt(r["id"], r["baseline"])


def _table(rows: list[dict]) -> list[str]:
    out = ["| Metric | Value [95% CI] | Test set | Baseline |", "|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['name']} | {_cell(r)} | {r['test_set']} | {_base(r)} |")
    return out


def _pct(v) -> str:
    return "-" if v is None else f"{100 * v:.1f}%"


def render(res: dict) -> str:
    intro = (f"Generated {res['generated_at']}. Seed {res['seed']}, {res['n_boot']} bootstrap resamples, drawn by group "
         "(person or script configuration). Intervals are 95%. Empty cells mean there are no sessions or only one "
         "class in that slice; they are marked `not attempted`. Real sessions (volunteer, browser) and simulated "
         "sessions are never mixed in one number. The headline is the real origin.")
    L = ["# Warrant evaluation results", "", intro, ""]
    if res.get("errors"):
        L += ["## Errors", ""] + [f"- {e}" for e in res["errors"]] + [""]
    if res["warnings"]:
        L += ["## Warnings", ""] + [f"- {w}" for w in res["warnings"]] + [""]
    if res["notes"]:
        L += ["## Notes", ""] + [f"- {n}" for n in res["notes"]] + [""]
    d = res["dataset"]
    L += ["## Data", "", f"{d['total']} sessions. Split: " + ", ".join(f"{k} {v}" for k, v in d["split"].items()) + ".", "",
          "| Origin | Sessions | Groups | Human | Scripted bot | LLM agent | Fraud |", "|---|---|---|---|---|---|---|"]
    for o, n in d["origin"].items():
        a = d["actor"][o]
        L.append(f"| {o} | {n} | {d['groups'][o]} | {a.get('human', 0)} | {a.get('scripted_bot', 0)} | "
                 f"{a.get('llm_agent', 0)} | {d['fraud'][o]['fraud']} |")
    sa = res["tables"]["split_audit"]
    audit = (f"Groups in both train and test: {len(sa['group_overlap'])} (must be 0). Groups in both test and "
             f"held-out: {', '.join(sa['test_heldout_overlap']) or 'none'}. Groups in both held-out and train: "
             f"{', '.join(sa['heldout_train_overlap']) or 'none'}. Unseen agent models in held-out: "
          f"{', '.join(sa['unseen_sources']) or 'none'}. Unseen attacks: {', '.join(sa['unseen_attacks']) or 'none'}.")
    L += ["", audit, ""]
    L += ["## How cost is counted", "", res.get("replay_rule", ""), ""]
    main_rows = [r for r in res["metrics"] if not r["id"].startswith(("ablation.", "leakage."))]
    for og, title in (("real", "Headline: real sessions (volunteer and browser)"), ("simulated", "Simulated sessions")):
        L += [f"## {title}", ""] + _table([r for r in main_rows if r["origin"] == og]) + [""]

    L += ["## By single origin (test split)", "", "| Origin | Test n | Actor macro-F1 | Fraud ROC-AUC | Cost per 1,000 |", "|---|---|---|---|---|"]
    for o, t in res["tables"]["by_origin"].items():
        L.append(f"| {o} | {t['test_n']} | {_fmt('x', t['actor_macro_f1'])} | {_fmt('x', t['fraud_roc_auc'])} | "
                 f"{_fmt('cost.', t['cost_per_1000'])} |")
    L += ["", "## Cost against each policy (test split)", ""]
    for og, t in res["tables"]["cost"].items():
        L += [f"**{og}**", ""]
        if not t:
            L += ["not attempted: no test sessions", ""]
            continue
        L += ["| Policy | Rs per 1,000 | Fraud allowed | Honest agents not allowed | Honest humans not allowed |", "|---|---|---|---|---|"]
        for p in t.values():
            if isinstance(p, dict):
                L.append(f"| {p['label']} | {_fmt('cost.', p['cost_per_1000'])} | {_pct(p['fraud_allowed'])} | "
                         f"{_pct(p['honest_agent_not_allowed'])} | {_pct(p['honest_human_not_allowed'])} |")
        verdict = (f"Beats the Round 1 rule: {'yes' if t['beats_round1_rule'] else 'NO'}. "
                   f"Beats the strong rule: {'yes' if t['beats_strong_rule'] else 'NO'}.")
        L += ["", verdict, ""]
    L += ["## Friction on honest sessions (test split)", "", "| Origin | Who | n | Allow | Step-up | Hold | Block |", "|---|---|---|---|---|---|---|"]
    for og, t in res["tables"]["friction"].items():
        for who, v in t.items():
            L.append(f"| {og} | {who.replace('_', ' ')} | {v['n']} | {_pct(v['allow'])} | {_pct(v['step_up'])} | "
                     f"{_pct(v['hold'])} | {_pct(v['block'])} |")
    leak = [r for r in res["metrics"] if r["id"].startswith("leakage.")]
    if leak:
        L += ["", "## Leakage audit: best single feature", ""] + _table(leak)
        for og, t in res["tables"].get("leakage", {}).items():
            for task, v in t.items():
                top = v.get("top", [])
                if top:
                    L += ["", f"{og} {task} top features: " + ", ".join(f"{x['feature']} {x['score']:.3f}" for x in top)]
                if v.get("warn"):
                    L += ["", f"**{v['message']}**"]
    abl = [r for r in res["metrics"] if r["id"].startswith("ablation.")]
    if abl:
        L += ["", "## Ablations (baseline column is the full model)", ""] + _table(abl)
    return "\n".join(L) + "\n"
