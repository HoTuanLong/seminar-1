import csv
import re
from pathlib import Path

import runtime

NAME = "defects4j"
LANGUAGE = "java"
REPO = runtime.ROOT / "benchmarks" / "defects4j"
FL_NOTE = "oracle-assisted file-level fault localization (defects4j export classes.modified)"
PREPARE_TIMEOUT = 1800
D4J_ENV = "export TZ=America/Los_Angeles\n"  # Defects4J tests assume this timezone


def list_tasks():
    tasks = []
    for csv_file in sorted((REPO / "framework" / "projects").glob("*/active-bugs.csv")):
        with open(csv_file, newline="") as f:
            tasks += [f"{csv_file.parent.name}-{row['bug.id']}" for row in csv.DictReader(f)]
    return sorted(tasks)


def version():
    return runtime.git_commit(REPO)


def split_id(task_id):
    pid, bid = task_id.rsplit("-", 1)
    return pid, bid


def prepare(task_id, timeout):
    pid, bid = split_id(task_id)
    base = runtime.CACHE / NAME / task_id
    if not (base / ".prepared").exists():
        runtime.remove_tree(base)
        base.mkdir(parents=True)
        script = D4J_ENV + f"""set -e
defects4j checkout -p {pid} -v {bid}b -w /work/repo
cd /work/repo
defects4j compile
defects4j export -p classes.modified -o /work/classes.modified
defects4j export -p dir.src.classes -o /work/dir.src.classes
defects4j export -p tests.trigger -o /work/tests.trigger
"""
        code, out, timed_out = runtime.docker_run(script, {str(base): "/work"}, max(timeout, PREPARE_TIMEOUT),
                                                  network=True)
        (base.parent / f"{task_id}.prepare.log").write_text(out)
        if code != 0 or timed_out:
            raise runtime.EnvError(f"defects4j checkout/compile failed: {runtime.tail(out, 1500)}")
        (base / ".prepared").write_text("ok")
    src_dir = (base / "dir.src.classes").read_text().strip()
    classes = (base / "classes.modified").read_text().split()
    files = sorted(f"{src_dir}/{c.split('$')[0].replace('.', '/')}.java" for c in classes)
    missing = [f for f in files if not (base / "repo" / f).exists()]
    if not files or missing:
        raise runtime.Unavailable(f"modified source files not found: {missing or 'none listed'}")
    return {"dataset": NAME, "id": task_id, "base": str(base), "root": "repo", "files": files,
            "language": LANGUAGE, "trigger_tests": (base / "tests.trigger").read_text().split()}


def _test(task, workdir, timeout, relevant):
    script = D4J_ENV + f"""cd /work/repo
defects4j compile > /work/compile.log 2>&1 || {{ tail -c 4000 /work/compile.log; exit {runtime.COMPILE_EXIT}; }}
rm -f failing_tests
defects4j test {'-r' if relevant else ''}
"""
    code, out, timed_out = runtime.docker_run(script, {str(workdir): "/work"}, timeout)
    failing_file = Path(workdir) / "repo" / "failing_tests"
    details = failing_file.read_text(errors="replace") if failing_file.exists() else ""
    failing = sorted(set(re.findall(r"^--- (\S+)", details, re.M)))
    # not anchored: stderr progress dots and the stdout summary interleave, so the count
    # sometimes lands mid-line ("Running ant (run.dev.tests)..... Failing tests: 5")
    count = re.search(r"Failing tests: (\d+)", out)
    res = {"status": runtime.FAILED, "tests_passed": None, "tests_failed": len(failing), "tests_skipped": 0,
           "output": out + ("\n" + details if details else ""),
           "feedback": runtime.tail(out if not details else details[:3000], 3000)}
    if timed_out:
        res["status"] = runtime.TIMEOUT
    elif code == runtime.COMPILE_EXIT:
        res["status"] = runtime.COMPILE_ERROR
    elif code != 0 or not count:
        res["status"] = runtime.ENV_ERROR
    elif int(count.group(1)) == 0:
        res["status"] = runtime.PASSED
    return res, failing


def run_tests(task, workdir, timeout):
    return _test(task, workdir, timeout, relevant=True)[0]


def apply_reference(task, workdir):
    # Defects4J stores <bid>.src.patch as the fixed->buggy diff, so it is applied in reverse.
    pid, bid = split_id(task["id"])
    patch = (REPO / "framework" / "projects" / pid / "patches" / f"{bid}.src.patch").read_text(errors="replace")
    err = runtime.apply_patch(patch, Path(workdir) / "repo", reverse=True)
    if err:
        raise runtime.EnvError(f"reference patch does not apply: {err}")


def extra_check(task, cand_dir, ref_dir, timeout, seed):
    def full(workdir):
        res, failing = _test(task, workdir, timeout, relevant=False)
        return None if res["status"] not in (runtime.PASSED, runtime.FAILED) else {"failing": failing}

    ref = runtime.cached(runtime.CACHE / "baseline" / NAME / f"{task['id']}.full.json", lambda: full(ref_dir))
    cand = full(cand_dir)
    if ref is None or cand is None:
        return "UNVERIFIED", {"reason": "full test suite run failed or timed out", "checked": False}
    regressions = sorted(set(cand["failing"]) - set(ref["failing"]))
    if regressions:
        return "INCORRECT", {"reason": "tests of the full developer suite fail with this patch but pass "
                                       "with the reference fix", "regressions": regressions}
    return "UNVERIFIED", {"reason": "passes the full developer test suite (necessary, not sufficient, "
                                    "for correctness)"}
