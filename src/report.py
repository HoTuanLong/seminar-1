import csv
import json
import sys
from collections import Counter
from pathlib import Path

COLUMNS = ["dataset", "task_id", "strategy", "attempts", "status", "correctness", "correctness_checked",
           "tests_passed", "tests_failed", "duration_seconds", "input_tokens", "output_tokens", "patch_path", "reason"]
EVALUABLE = {"PASSED", "FAILED", "COMPILE_ERROR", "INVALID_PATCH", "TIMEOUT"}
UNAVAILABLE = {"SKIPPED", "ENV_ERROR"}
STATUSES = ["PASSED", "FAILED", "COMPILE_ERROR", "INVALID_PATCH", "TIMEOUT", "ENV_ERROR", "API_ERROR", "SKIPPED"]


def load_rows(run_dir):
    rows = []
    for path in sorted((run_dir / "tasks").glob("*/*.json")):
        rows += json.loads(path.read_text())
    return rows


def load_attempts(run_dir):
    path = run_dir / "attempts.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def rate(num, den):
    return f"{num}/{den} ({100 * num / den:.1f}%)" if den else f"{num}/0 (n/a)"


def mean(values):
    values = [v for v in values if v is not None]
    return f"{sum(values) / len(values):.2f}" if values else "n/a"


def metrics(rows, available):
    evaluable = [r for r in rows if r["status"] in EVALUABLE]
    plausible = [r for r in evaluable if r["status"] == "PASSED"]
    count = Counter(r.get("correctness") for r in plausible)
    checked = [r for r in plausible if r.get("correctness_checked")]
    return {
        "selected": len(rows),
        "coverage": rate(len(rows), available),
        "unavailable": sum(r["status"] in UNAVAILABLE for r in rows),
        "api_error": sum(r["status"] == "API_ERROR" for r in rows),
        "evaluable": len(evaluable),
        "plausible": rate(len(plausible), len(evaluable)),
        "verified": rate(count["VERIFIED"], len(evaluable)),
        "incorrect_plausible": rate(count["INCORRECT"], len(checked)),
        "unverified": count["UNVERIFIED"],
        "avg_attempts": mean([r["attempts"] for r in evaluable]),
        "avg_seconds": mean([r.get("duration_seconds") for r in evaluable]),
        "input_tokens": sum(r.get("input_tokens") or 0 for r in rows),
        "output_tokens": sum(r.get("output_tokens") or 0 for r in rows),
        "avg_input_tokens": mean([r.get("input_tokens") for r in evaluable]),
        "avg_output_tokens": mean([r.get("output_tokens") for r in evaluable]),
    }


def table(header, lines):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in line) + " |" for line in lines]
    return "\n".join(out)


def write_reports(run_dir):
    run_dir = Path(run_dir)
    manifest = json.loads((run_dir / "manifest.json").read_text())
    rows, attempts = load_rows(run_dir), load_attempts(run_dir)

    with open(run_dir / "summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    groups = sorted({(r["dataset"], r["strategy"]) for r in rows})
    stats = {g: metrics([r for r in rows if (r["dataset"], r["strategy"]) == g],
                        manifest["benchmarks"][g[0]]["available_tasks"]) for g in groups}
    md = [f"# APR experiment report: {manifest['run_id']}", "",
          "## 1. Configuration", "",
          table(["key", "value"], [
              ["created", manifest["created"]], ["model", manifest["llm"]["model"]],
              ["temperature", "not sent (reasoning model)" if manifest["llm"].get("reasoning_effort")
               else manifest["llm"]["temperature"]],
              ["reasoning effort", manifest["llm"].get("reasoning_effort", "off")], ["endpoint", manifest["llm"]["base_url"]],
              ["strategy", manifest["strategy"]], ["max attempts (feedback)", manifest["max_attempts"]],
              ["sample / seed", f"{manifest['sample']} / {manifest['seed']}"],
              ["timeout per test run (s)", manifest["timeout"]], ["finished", manifest["finished"]]]),
          "", table(["benchmark", "commit", "available", "selected", "fault localization"],
                    [[n, b["commit"][:12], b["available_tasks"], len(b["selected"]), b["fault_localization"]]
                     for n, b in manifest["benchmarks"].items()]),
          "", "## 2. Coverage and task validity", "",
          "Unavailable = SKIPPED (benchmark metadata, bug not reproduced, reference fix failing) or ENV_ERROR "
          "(checkout/dependency/runtime problems). These are excluded from repair-rate denominators.", "",
          table(["dataset", "strategy", "selected", "coverage", "evaluable", "unavailable", "API errors"],
                [[d, s, m["selected"], m["coverage"], m["evaluable"], m["unavailable"], m["api_error"]]
                 for (d, s), m in stats.items()]),
          "", "## 3. Repair results (per benchmark)", "",
          "Plausible = passes the benchmark tests used for validation. Verified rate uses all evaluable tasks "
          "as denominator. Incorrect-plausible rate uses plausible patches whose additional check actually ran.", "",
          table(["dataset", "strategy", "plausible", "verified", "incorrect plausible", "unverified plausible",
                 "avg attempts", "avg time (s)"],
                [[d, s, m["plausible"], m["verified"], m["incorrect_plausible"], m["unverified"],
                  m["avg_attempts"], m["avg_seconds"]] for (d, s), m in stats.items()]),
          "", "### Final status distribution", "",
          table(["dataset", "strategy"] + STATUSES,
                [[d, s] + [sum(r["status"] == st for r in rows if (r["dataset"], r["strategy"]) == (d, s))
                           for st in STATUSES] for d, s in groups]),
          "", "### Status of every LLM attempt", "",
          table(["dataset", "attempt"] + STATUSES,
                [[d, n] + [sum(a["status"] == st for a in attempts if (a["dataset"], a["attempt"]) == (d, n))
                           for st in STATUSES]
                 for d, n in sorted({(a["dataset"], a["attempt"]) for a in attempts})])]

    md += ["", "## 4. Direct vs. feedback repair", ""]
    if manifest["strategy"] == "both":
        md.append("Both strategies share the identical first attempt; feedback repair adds up to "
                  f"{manifest['max_attempts'] - 1} further attempts on the same tasks.")
        lines = []
        for d in sorted({r["dataset"] for r in rows}):
            fixed = {s: {r["task_id"] for r in rows if r["dataset"] == d and r["strategy"] == s
                         and r["status"] == "PASSED"} for s in ("direct", "feedback")}
            lines.append([d, len(fixed["direct"]), len(fixed["feedback"]), len(fixed["feedback"] - fixed["direct"]),
                          ", ".join(sorted(fixed["feedback"] - fixed["direct"])) or "-"])
        md += ["", table(["dataset", "direct plausible", "feedback plausible", "gained by feedback", "tasks"], lines)]
    else:
        md.append(f"Only `{manifest['strategy']}` was run; no comparison available.")

    md += ["", "## 5. Time and tokens", "",
           table(["dataset", "strategy", "input tokens", "output tokens", "avg input/task", "avg output/task"],
                 [[d, s, m["input_tokens"], m["output_tokens"], m["avg_input_tokens"], m["avg_output_tokens"]]
                  for (d, s), m in stats.items()]),
           "", "Token totals per strategy count the shared first attempt in both strategies.",
           "", "## 6. Patch overfitting (plausible but incorrect)", ""]
    incorrect = [a for a in attempts if a.get("correctness") == "INCORRECT"]
    if incorrect:
        lines = []
        for a in incorrect:
            ev = a.get("evidence", {})
            detail = ev.get("counterexamples", ev.get("regressions", []))[:1]
            lines.append([a["dataset"], a["task_id"], a["attempt"], json.dumps(detail, default=repr)[:200],
                          a["patch_path"].replace(".patch", ".correctness.json")])
        md.append(table(["dataset", "task", "attempt", "first counterexample / regression", "evidence file"], lines))
    else:
        md.append("No plausible patch was shown to be incorrect in this run.")
    md += ["", "## 7. Limitations and caveats", "",
           "- VERIFIED means identical to the developer fix, or (QuixBugs) no difference from the reference "
           "program on generated inputs; it is evidence, not a proof of correctness.",
           "- BugsInPy/Defects4J plausible patches without regressions in held-out tests stay UNVERIFIED.",
           "- QuixBugs graph programs have no input generator: their plausible patches stay UNVERIFIED.",
           "- BugsInPy and Defects4J use oracle-assisted file-level fault localization (see table in section 1).",
           "- Defects4J plausibility uses trigger + relevant tests (`defects4j test -r`); the full suite is the "
           "held-out check.",
           "- Tasks are not replaced when unavailable; rates use evaluable tasks as denominator.",
           "- Do not compare a single pooled number across benchmarks; use the per-benchmark rows.", ""]
    (run_dir / "report.md").write_text("\n".join(md))


if __name__ == "__main__":
    write_reports(sys.argv[1])
