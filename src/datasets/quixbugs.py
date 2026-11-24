import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import runtime

NAME = "quixbugs"
LANGUAGE = "python"
REPO = runtime.ROOT / "benchmarks" / "QuixBugs"
FL_NOTE = "single-file programs: the buggy file is part of the task definition"
PER_TEST_TIMEOUT = 10
FUZZ_INPUTS = 200
GRAPH_PROGRAMS = {"breadth_first_search", "depth_first_search", "detect_cycle", "minimum_spanning_tree",
                  "reverse_linked_list", "shortest_path_length", "shortest_path_lengths",
                  "shortest_paths", "topological_ordering"}


def list_tasks():
    return sorted(p.stem for p in (REPO / "python_programs").glob("*.py")
                  if (REPO / "python_testcases" / f"test_{p.stem}.py").exists())


def version():
    return runtime.git_commit(REPO)


def prepare(task_id, timeout):
    base = runtime.CACHE / NAME / task_id
    if not base.exists():
        tmp = base.with_name(base.name + ".tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        # reference programs are deliberately not copied
        for d in ("python_programs", "python_testcases", "json_testcases"):
            shutil.copytree(REPO / d, tmp / d)
        shutil.copy(REPO / "conftest.py", tmp / "conftest.py")
        tmp.rename(base)
    return {"dataset": NAME, "id": task_id, "base": str(base), "root": "",
            "files": [f"python_programs/{task_id}.py"], "language": LANGUAGE}


def run_tests(task, workdir, timeout, full=False):
    name = task["id"]
    script = (f"cd /work && python3 -m py_compile python_programs/{name}.py || exit {runtime.COMPILE_EXIT}\n"
              f"python3 -m pytest -q --tb=short -rs -p no:cacheprovider --timeout={PER_TEST_TIMEOUT} "
              f"--junitxml=/work/.junit.xml python_testcases/test_{name}.py")
    junit = Path(workdir) / ".junit.xml"
    junit.unlink(missing_ok=True)
    code, out, timed_out = runtime.docker_run(script, {str(workdir): "/work"}, timeout)
    return pytest_result(code, out, timed_out, junit)


def pytest_result(code, out, timed_out, junit):
    res = {"status": runtime.FAILED, "tests_passed": 0, "tests_failed": 0, "tests_skipped": 0,
           "output": out, "feedback": runtime.tail(out)}
    if timed_out:
        res["status"] = runtime.TIMEOUT
        return res
    if code == runtime.COMPILE_EXIT:
        res["status"] = runtime.COMPILE_ERROR
        return res
    if junit.exists():
        suite = ET.parse(junit).getroot()
        suite = suite if suite.tag == "testsuite" else suite.find("testsuite")
        total, fail, err, skip = (int(suite.get(k, 0)) for k in ("tests", "failures", "errors", "skipped"))
        res.update(tests_passed=total - fail - err - skip, tests_failed=fail + err, tests_skipped=skip)
    elif code not in (1, 2, 5):
        res["status"] = runtime.ENV_ERROR
        return res
    # Zero executed tests never counts as a repair.
    if code == 0 and res["tests_failed"] == 0 and res["tests_passed"] > 0:
        res["status"] = runtime.PASSED
    return res


def apply_reference(task, workdir):
    shutil.copy(REPO / "correct_python_programs" / f"{task['id']}.py",
                Path(workdir) / "python_programs" / f"{task['id']}.py")


def extra_check(task, cand_dir, ref_dir, timeout, seed):
    name = task["id"]
    if name in GRAPH_PROGRAMS:
        return "UNVERIFIED", {"reason": "no input generator for graph-based programs", "checked": False}
    script = (f"python3 /app/src/datasets/quixbugs_fuzz.py {name} /work/python_programs/{name}.py "
              f"/benchmarks/QuixBugs/correct_python_programs/{name}.py {seed} {FUZZ_INPUTS}")
    code, out, timed_out = runtime.docker_run(script, {str(cand_dir): "/work"}, timeout)
    lines = out.strip().splitlines()
    try:
        result = json.loads(lines[-1])
    except (IndexError, json.JSONDecodeError):
        return "UNVERIFIED", {"reason": "differential testing failed to run", "output": runtime.tail(out, 1000),
                              "timed_out": timed_out, "checked": False}
    if result["counterexamples"]:
        return "INCORRECT", result
    if result["compared"] == 0:
        return "UNVERIFIED", {"reason": "no valid generated inputs", **result, "checked": False}
    return "VERIFIED", result
