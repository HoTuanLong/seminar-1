import json
import time
from pathlib import Path

import llm
import runtime
from runtime import API_ERROR, COMPILE_ERROR, ENV_ERROR, FAILED, INVALID_PATCH, PASSED, SKIPPED, TIMEOUT

MAX_CONTEXT_CHARS = 300_000  # larger files are skipped, not truncated
STOP_STATUSES = {PASSED, API_ERROR, ENV_ERROR}


def evaluate(adapter, task, patch, cfg, label):
    error = runtime.validate_patch(patch, task["files"])
    if error:
        return {"status": INVALID_PATCH, "output": error, "feedback": error}
    ws = runtime.fresh_workspace(task, label)
    try:
        error = runtime.apply_patch(patch, ws / task["root"])
        if error:
            msg = f"git apply failed: {error}"
            return {"status": INVALID_PATCH, "output": msg, "feedback": msg}
        res = adapter.run_tests(task, ws, cfg["timeout"])
        if res["status"] == TIMEOUT:
            res["feedback"] = f"Test run exceeded {cfg['timeout']} s (possible infinite loop).\n" + res["feedback"]
        if res["status"] == PASSED:
            res["correctness"], res["evidence"] = assess(adapter, task, ws, cfg)
        return res
    finally:
        runtime.remove_tree(ws)


def assess(adapter, task, ws, cfg):
    ref = runtime.fresh_workspace(task, "reference")
    try:
        adapter.apply_reference(task, ref)
        if runtime.same_files(ws / task["root"], ref / task["root"], task["files"]):
            return "VERIFIED", {"reason": "identical to the developer fix (whitespace-insensitive)"}
        return adapter.extra_check(task, ws, ref, cfg["timeout"], cfg["seed"])
    except runtime.EnvError as e:
        return "UNVERIFIED", {"reason": str(e), "checked": False}
    finally:
        runtime.remove_tree(ref)


def baseline(adapter, task, cfg):
    path = runtime.CACHE / "baseline" / task["dataset"] / f"{task['id']}.json"
    if path.exists():
        return json.loads(path.read_text())
    path.parent.mkdir(parents=True, exist_ok=True)
    ws = runtime.fresh_workspace(task, "buggy")
    try:
        buggy = adapter.run_tests(task, ws, cfg["timeout"])
    finally:
        runtime.remove_tree(ws)
    ws = runtime.fresh_workspace(task, "reference")
    try:
        adapter.apply_reference(task, ws)
        ref = adapter.run_tests(task, ws, cfg["timeout"])
    except runtime.EnvError as e:
        ref = {"status": ENV_ERROR, "output": str(e)}
    finally:
        runtime.remove_tree(ws)
    path.with_suffix(".buggy.log").write_text(buggy["output"])
    path.with_suffix(".reference.log").write_text(ref["output"])
    reason = None
    if buggy["status"] == PASSED:
        reason = "buggy version passes the tests (bug not reproduced)"
    elif buggy["status"] == ENV_ERROR:
        reason = "buggy version could not be tested (environment error)"
    elif ref["status"] != PASSED:
        reason = f"reference fix does not pass the tests ({ref['status']})"
    result = {"buggy_status": buggy["status"], "reference_status": ref["status"], "reason": reason,
              "failure": buggy.get("feedback", "")}
    if {buggy["status"], ref["status"]} <= {PASSED, FAILED, COMPILE_ERROR}:
        path.write_text(json.dumps(result, indent=1))
    return result


def run_task(adapter, task_id, cfg, client, run_dir, log):
    strategies = ["direct", "feedback"] if cfg["strategy"] == "both" else [cfg["strategy"]]
    row = {"dataset": adapter.NAME, "task_id": task_id}

    def not_evaluated(status, reason):
        return [dict(row, strategy=s, attempts=0, status=status, reason=reason) for s in strategies]

    try:
        task = adapter.prepare(task_id, cfg["timeout"])
    except runtime.Unavailable as e:
        return not_evaluated(SKIPPED, str(e))
    except runtime.EnvError as e:
        return not_evaluated(ENV_ERROR, str(e))
    base = baseline(adapter, task, cfg)
    if base["reason"]:
        transient = {base["buggy_status"], base["reference_status"]} & {ENV_ERROR, TIMEOUT}
        return not_evaluated(ENV_ERROR if transient else SKIPPED, "baseline: " + base["reason"])
    root = Path(task["base"]) / task["root"]
    sources = {f: (root / f).read_text(errors="replace") for f in task["files"]}
    if sum(map(len, sources.values())) > MAX_CONTEXT_CHARS:
        return not_evaluated(SKIPPED, f"buggy source files exceed {MAX_CONTEXT_CHARS} characters")

    out_dir = Path(run_dir) / "patches" / adapter.NAME / task_id
    out_dir.mkdir(parents=True, exist_ok=True)

    def attempt(number, strategy, previous):
        prefix = out_dir / f"attempt{number}"
        messages = llm.build_messages(task, sources, base["failure"], previous)
        prefix.with_suffix(".prompt.json").write_text(json.dumps(messages, indent=1))
        rec = dict(row, strategy=strategy, attempt=number, prompt_path=rel(prefix, ".prompt.json", run_dir),
                   response_path=None, patch_path=None, input_tokens=None, output_tokens=None)
        start = time.time()
        try:
            text, usage, latency = client.complete(messages)
        except llm.LLMError as e:
            rec.update(status=API_ERROR, error=str(e), duration_seconds=round(time.time() - start, 2))
            log(rec)
            return rec, None
        prefix.with_suffix(".response.txt").write_text(text)
        patch = llm.extract_patch(text)
        prefix.with_suffix(".patch").write_text(patch)
        res = evaluate(adapter, task, patch, cfg, f"attempt{number}")
        prefix.with_suffix(".test.log").write_text(res.get("output", ""))
        rec.update(usage, latency_seconds=round(latency, 2), response_path=rel(prefix, ".response.txt", run_dir),
                   patch_path=rel(prefix, ".patch", run_dir), status=res["status"],
                   tests_passed=res.get("tests_passed"), tests_failed=res.get("tests_failed"),
                   tests_skipped=res.get("tests_skipped"), test_output=runtime.tail(res.get("output", ""), 2000),
                   test_log_path=rel(prefix, ".test.log", run_dir), correctness=res.get("correctness", ""),
                   duration_seconds=round(time.time() - start, 2))
        if "evidence" in res:
            prefix.with_suffix(".correctness.json").write_text(json.dumps(res["evidence"], indent=1, default=repr))
            rec["evidence"] = res["evidence"]
            rec["correctness_checked"] = res["evidence"].get("checked", True)
        log(rec)
        return rec, {"patch": patch, "status": res["status"], "feedback": res.get("feedback", "")}

    first = attempt(1, "+".join(strategies), None)
    rows = []
    if "direct" in strategies:
        rows.append(summarize(row, "direct", [first[0]]))
    if "feedback" in strategies:
        history = [first]
        while history[-1][0]["status"] not in STOP_STATUSES and len(history) < cfg["max_attempts"]:
            history.append(attempt(len(history) + 1, "feedback", history[-1][1]))
        rows.append(summarize(row, "feedback", [rec for rec, _ in history]))
    return rows


def rel(prefix, suffix, run_dir):
    return str(prefix.with_suffix(suffix).relative_to(run_dir))


def summarize(row, strategy, attempts):
    last = attempts[-1]
    total = lambda key: sum(a.get(key) or 0 for a in attempts)
    return dict(row, strategy=strategy, attempts=len(attempts), status=last["status"],
                correctness=last.get("correctness", ""),
                correctness_checked=last.get("correctness_checked", False), tests_passed=last.get("tests_passed"),
                tests_failed=last.get("tests_failed"), duration_seconds=round(total("duration_seconds"), 2),
                input_tokens=total("input_tokens"), output_tokens=total("output_tokens"),
                patch_path=last.get("patch_path"), reason=last.get("error", ""))
