"""Aggregate LLM-judge verdicts: agreement between judges, consensus labels, the human-review queue,
and the correct-patch rate they imply.

  python3 src/judge_report.py                 # every judge under results/judge/
  python3 src/judge_report.py --judges a b c  # a subset
Writes results/judge/{labels.csv, human_review.csv, report.md}.
"""
import argparse
import csv
import json
import random
from collections import Counter
from itertools import combinations

import judge
import report

OUT = judge.OUT
LABELS = judge.LABELS


def load_verdicts(names):
    """{judge: {item_id: record}}; the last successful verdict per item wins."""
    verdicts = {}
    for path in sorted(OUT.glob("*/verdicts.jsonl")):
        name = path.parent.name
        if names and name not in names:
            continue
        recs = {}
        for line in path.read_text().splitlines():
            rec = json.loads(line)
            if rec.get("label"):
                recs[rec["item_id"]] = rec
        if recs:
            verdicts[name] = recs
    return verdicts


def cohen_kappa(a, b):
    n = len(a)
    if not n:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[l] * cb[l] for l in LABELS) / (n * n)
    return None if pe == 1 else (po - pe) / (1 - pe)


def fleiss_kappa(rows):
    """rows: list of label lists, same number of raters per row."""
    if not rows or len(rows[0]) < 2:
        return None
    n, k = len(rows), len(rows[0])
    counts = [Counter(r) for r in rows]
    p_bar = sum((sum(c[l] ** 2 for l in LABELS) - k) / (k * (k - 1)) for c in counts) / n
    p_l = {l: sum(c[l] for c in counts) / (n * k) for l in LABELS}
    pe = sum(v * v for v in p_l.values())
    return None if pe == 1 else (p_bar - pe) / (1 - pe)


def fmt(x):
    return "n/a" if x is None else f"{x:.2f}"


def route(labels):
    """Decision rule: unanimous -> accept; with 3+ judges a strict majority of decided labels -> accept
    as majority; anything else -> human."""
    if len(set(labels)) == 1 and labels[0] != "unsure":
        return labels[0], "auto"
    top, votes = Counter(labels).most_common(1)[0]
    if len(labels) >= 3 and top != "unsure" and votes > len(labels) / 2:
        return top, f"majority {votes}/{len(labels)}"
    if "unsure" in labels:
        return "", "human: a judge is unsure"
    return "", "human: judges disagree"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--judges", nargs="+", help="judge directory names (default: all)")
    p.add_argument("--audit", type=int, default=20, help="random auto-labelled items also sent to humans")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args(argv)

    verdicts = load_verdicts(set(args.judges or []))
    if not verdicts:
        raise SystemExit(f"no verdicts under {OUT}")
    names = sorted(verdicts)
    all_ids = sorted(set().union(*verdicts.values()))
    common = [i for i in all_ids if all(i in verdicts[j] for j in names)]
    any_rec = lambda i: next(verdicts[j][i] for j in names if i in verdicts[j])

    # ---- per-item consensus and routing
    rows = []
    for item_id in all_ids:
        labels = [verdicts[j][item_id]["label"] for j in names if item_id in verdicts[j]]
        missing = [j for j in names if item_id not in verdicts[j]]
        consensus, how = route(labels) if not missing else ("", "pending: " + ", ".join(missing))
        rec = any_rec(item_id)
        rows.append({"item_id": item_id, "dataset": rec["dataset"], "task_id": rec["task_id"], "run": rec["run"],
                     "strategies": "+".join(rec["strategies"]), "machine_label": rec["machine_label"],
                     **{j: verdicts[j].get(item_id, {}).get("label", "") for j in names},
                     "consensus": consensus, "route": how})

    auto = [r for r in rows if r["route"] == "auto" and r["machine_label"] == "UNVERIFIED"]
    audit_ids = {r["item_id"] for r in random.Random(args.seed).sample(auto, min(args.audit, len(auto)))}
    for r in rows:
        if r["item_id"] in audit_ids:
            r["route"] = "auto + human audit (random sample)"

    with open(OUT / "labels.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    # ---- human review sheet
    review = [r for r in rows if r["route"].startswith("human") or r["item_id"] in audit_ids]
    with open(OUT / "human_review.csv", "w", newline="") as fh:
        fields = ["item_id", "dataset", "task_id", "route", "patch_path", "reference_note"]
        for j in names:
            fields += [f"{j}_label", f"{j}_reasoning", f"{j}_counterexample"]
        fields += ["human_label", "human_counterexample", "overfitting_type", "notes"]
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in review:
            rec = any_rec(r["item_id"])
            row = {"item_id": r["item_id"], "dataset": r["dataset"], "task_id": r["task_id"], "route": r["route"],
                   "patch_path": f"results/{rec['run']}/{rec['patch_path']}",
                   "reference_note": "developer fix: see the judge prompt (python3 src/judge.py --dry-run)"}
            for j in names:
                v = verdicts[j].get(r["item_id"], {})
                row.update({f"{j}_label": v.get("label", ""), f"{j}_reasoning": v.get("reasoning", ""),
                            f"{j}_counterexample": v.get("counterexample", "")})
            w.writerow(row)

    # ---- report
    lines = ["# LLM-as-a-judge report", "", f"Judges: {', '.join(f'`{j}`' for j in names)}",
             f"Patches judged by every judge: {len(common)} of {len(all_ids)}", ""]
    lines += ["## Label distribution per judge", "",
              report.table(["judge", *LABELS, "total"],
                           [[j, *[sum(v['label'] == l for v in verdicts[j].values()) for l in LABELS],
                             len(verdicts[j])] for j in names]), ""]
    if len(names) > 1 and common:
        lines += ["## Agreement between judges", ""]
        pair_rows = []
        for a, b in combinations(names, 2):
            la = [verdicts[a][i]["label"] for i in common]
            lb = [verdicts[b][i]["label"] for i in common]
            pair_rows.append([a, b, f"{sum(x == y for x, y in zip(la, lb)) / len(common):.0%}", fmt(cohen_kappa(la, lb))])
        lines += [report.table(["judge A", "judge B", "raw agreement", "Cohen's kappa"], pair_rows), ""]
        if len(names) > 2:
            lines += [f"Fleiss' kappa (all judges): **{fmt(fleiss_kappa([[verdicts[j][i]['label'] for j in names] for i in common]))}**", ""]
        lines += ["Kappa: < 0.2 poor, 0.2-0.4 fair, 0.4-0.6 moderate, 0.6-0.8 substantial, > 0.8 almost perfect.", ""]

    known = [i for i in all_ids if any_rec(i)["machine_label"] in ("VERIFIED", "INCORRECT")]
    if known:
        expect = {"VERIFIED": "correct", "INCORRECT": "overfitting"}
        lines += ["## Calibration on patches with a known answer", "",
                  report.table(["judge", "known patches", "agrees with the machine label"],
                               [[j, n := sum(i in verdicts[j] for i in known),
                                 f"{sum(verdicts[j][i]['label'] == expect[any_rec(i)['machine_label']] for i in known if i in verdicts[j]) / n:.0%}" if n else "n/a"]
                                for j in names]), ""]

    routes = Counter(r["route"] for r in rows if r["machine_label"] == "UNVERIFIED")
    lines += ["## Routing of the UNVERIFIED patches", "",
              report.table(["route", "patches"], [[k, v] for k, v in sorted(routes.items())]), "",
              f"`human_review.csv` lists {len(review)} patches for people to label "
              f"({len(audit_ids)} of them are a random audit of unanimous verdicts).", ""]

    # UNVERIFIED verdicts per dataset
    per = Counter((r["dataset"], r["consensus"] or "open") for r in rows if r["machine_label"] == "UNVERIFIED")
    lines += ["## Consensus on the UNVERIFIED patches per dataset", "",
              report.table(["dataset", "correct", "overfitting", "open"],
                           [[d, per[(d, "correct")], per[(d, "overfitting")], per[(d, "open")]]
                            for d in sorted({d for d, _ in per})]), ""]

    # correct-patch rate (feedback strategy), with the human queue still open
    lines += ["## Correct-patch rate implied by the judges (feedback strategy)", ""]
    rate_rows = []
    by_item = {r["item_id"]: r for r in rows}
    for run in sorted({r["run"] for r in rows}):
        with open(judge.RESULTS / run / "summary.csv") as fh:
            summ = [s for s in csv.DictReader(fh) if s["strategy"] == "feedback"]
        evaluable = [s for s in summ if s["status"] in report.EVALUABLE]
        passed = [s for s in evaluable if s["status"] == "PASSED"]
        verified = sum(s["correctness"] == "VERIFIED" for s in passed)
        judged = [by_item.get(f"{run}/{s['task_id']}/{s['patch_path'].rsplit('/', 1)[-1]}")
                  for s in passed if s["correctness"] == "UNVERIFIED"]
        ok = sum(1 for r in judged if r and r["consensus"] == "correct")
        open_ = sum(1 for r in judged if not r or not r["consensus"])
        n = len(evaluable)
        rate_rows.append([run, n, f"{len(passed)} ({len(passed) / n:.1%})", verified, ok, open_,
                          f"{(verified + ok) / n:.1%} – {(verified + ok + open_) / n:.1%}"])
    lines += [report.table(["run", "evaluable", "plausible", "VERIFIED", "judged correct (unanimous or majority)",
                            "open (human queue / not judged)", "correct rate"], rate_rows), "",
              "The range closes once the human queue is labelled. Unanimous verdicts are accepted only "
              "after the random audit confirms the judges agree with people.", ""]
    (OUT / "report.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
