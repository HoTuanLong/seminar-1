import re
import threading
import xml.etree.ElementTree as ET
from pathlib import Path

import runtime

NAME = "bugsinpy"
LANGUAGE = "python"
REPO = runtime.ROOT / "benchmarks" / "BugsInPy"
FL_NOTE = "oracle-assisted file-level fault localization (file paths of the developer patch)"
PREPARE_TIMEOUT = 3600
PYTEST_FALLBACK = "pytest==6.2.5"  # last pytest supporting Python 3.6-3.10
_mirror_locks = {}
_locks_guard = threading.Lock()


def parse_info(path):
    return dict(re.findall(r'(\w+)\s*=\s*"([^"]*)"', Path(path).read_text()))


def split_id(task_id):
    project, bug = task_id.rsplit("-", 1)
    return project, bug


def list_tasks():
    tasks = []
    for project in (REPO / "projects").iterdir():
        if (project / "project.info").exists() and parse_info(project / "project.info").get("status") == "OK":
            tasks += [f"{project.name}-{b.name}" for b in (project / "bugs").iterdir() if (b / "bug.info").exists()]
    return sorted(tasks)


def version():
    return runtime.git_commit(REPO)


def is_test_path(path):
    parts = Path(path).parts
    name = parts[-1]
    return any(p in ("test", "tests", "testing") for p in parts[:-1]) or name.startswith("test") \
        or name.endswith("_test.py") or name == "conftest.py"


def is_test_module(path):
    p = Path(path)
    return p.suffix == ".py" and (p.name.startswith("test") or p.name.endswith("_test.py")
                                  or (p.name == "__init__.py" and p.parent.name.startswith("test")))


def bug_dir(task_id):
    project, bug = split_id(task_id)
    return REPO / "projects" / project / "bugs" / bug


def source_files(task_id):
    paths = runtime.patch_paths((bug_dir(task_id) / "bug_patch.txt").read_text(errors="replace"))
    return sorted({p for p in paths if p and p != "/dev/null" and p.endswith(".py") and not is_test_path(p)})


def setup_text(task_id):
    path = bug_dir(task_id) / "setup.sh"
    return path.read_text(errors="replace") if path.exists() else ""


def ensure_mirror(project, url):
    with _locks_guard:
        lock = _mirror_locks.setdefault(project, threading.Lock())
    with lock:
        if (runtime.CACHE / "bugsinpy-repos" / f"{project}.git").exists():
            return
        script = (f"set -e; mkdir -p /cache/bugsinpy-repos; cd /cache/bugsinpy-repos; rm -rf {project}.git.tmp\n"
                  f"git clone --bare --quiet '{url}' {project}.git.tmp && mv {project}.git.tmp {project}.git")
        code, out, timed_out = runtime.docker_run(script, {}, PREPARE_TIMEOUT, network=True)
        if code != 0 or timed_out:
            raise runtime.EnvError(f"cloning {url} failed: {runtime.tail(out, 1000)}")


def prepare(task_id, timeout):
    project, bug = split_id(task_id)
    info = parse_info(bug_dir(task_id) / "bug.info")
    files = source_files(task_id)
    if not files:
        raise runtime.Unavailable("developer patch metadata lists no non-test source file")
    base = runtime.CACHE / NAME / task_id
    task = {"dataset": NAME, "id": task_id, "base": str(base), "root": project, "files": files,
            "language": LANGUAGE, "python": info.get("python_version", "").strip(),
            "test_files": [t for t in info.get("test_file", "").split(";") if is_test_module(t)],
            "reinstall": "setup.py install" in setup_text(task_id),
            "pythonpath": ":".join(f"/work/{project}/" + p.split("/", 1)[1]
                                   for p in info.get("pythonpath", "").split(";") if "/" in p)}
    if (base / ".prepared").exists():
        return task
    url = parse_info(REPO / "projects" / project / "project.info")["github_url"]
    ensure_mirror(project, url)
    runtime.remove_tree(base)
    base.mkdir(parents=True)
    script = f"""set -e
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0='url./cache/bugsinpy-repos/{project}.git.insteadOf' GIT_CONFIG_VALUE_0='{url}'
bugsinpy-checkout -p {project} -v 0 -i {bug} -w /work
test -f /work/{project}/bugsinpy_bug.info || {{ echo 'checkout failed'; exit 1; }}
test -x /opt/py/{task['python']}/bin/python3 || {{ echo 'python {task['python']} not installed'; exit 1; }}
cd /work/{project}
PATH=/opt/py/{task['python']}/bin:$PATH bugsinpy-compile
test -f bugsinpy_compile_flag -a -x env/bin/python || {{ echo 'compile failed'; exit 1; }}
# some bugs use pytest without listing it; avoid the system pytest
if grep -qE '(^|[[:space:]])(pytest|py[.]test)' bugsinpy_run_test.sh && ! env/bin/python -c 'import pytest' 2>/dev/null; then
  env/bin/pip install -q {PYTEST_FALLBACK}
fi
env/bin/python --version
"""
    code, out, timed_out = runtime.docker_run(script, {str(base): "/work"}, max(timeout, PREPARE_TIMEOUT), network=True)
    (base.parent / f"{task_id}.prepare.log").write_text(out)
    if code != 0 or timed_out:
        raise runtime.EnvError(f"bugsinpy checkout/compile failed: {runtime.tail(out, 1500)}")
    (base / ".prepared").write_text("ok")
    return task


def _shell_prelude(task):
    project = task["root"]
    return (f"cd /work/{project} && . env/bin/activate\n"
            + (f"export PYTHONPATH='{task['pythonpath']}'\n" if task["pythonpath"] else ""))


def run_tests(task, workdir, timeout):
    # judged by exit code: bugsinpy-test greps for "passed" and misreports "1 failed, 1 passed"
    files = " ".join(task["files"])
    # bugs installed via `setup.py install` must be reinstalled to test the patched code
    reinstall = (f"python setup.py -q install > /work/.reinstall.log 2>&1 || "
                 f"{{ tail -c 3000 /work/.reinstall.log; exit {runtime.COMPILE_EXIT}; }}") if task.get("reinstall") else ""
    script = _shell_prelude(task) + f"""python -m py_compile {files} || exit {runtime.COMPILE_EXIT}
{reinstall}
rc=0
while IFS= read -r cmd || [ -n "$cmd" ]; do
  cmd=$(printf '%s' "$cmd" | tr -d '\\r')
  [ -z "${{cmd// }}" ] && continue
  echo "@@RUN $cmd"
  if bash -c "$cmd"; then echo "@@PASS"; else echo "@@FAIL"; rc=1; fi
done < bugsinpy_run_test.sh
exit $rc
"""
    code, out, timed_out = runtime.docker_run(script, {str(workdir): "/work"}, timeout)
    passed, failed = out.count("\n@@PASS"), out.count("\n@@FAIL")
    res = {"status": runtime.FAILED, "tests_passed": passed, "tests_failed": failed, "tests_skipped": 0,
           "output": out, "feedback": runtime.tail(out)}
    if timed_out:
        res["status"] = runtime.TIMEOUT
    elif code == runtime.COMPILE_EXIT:
        res["status"] = runtime.COMPILE_ERROR
    elif passed + failed == 0:
        res["status"] = runtime.ENV_ERROR
    elif code == 0 and failed == 0:
        res["status"] = runtime.PASSED
    return res


def apply_reference(task, workdir):
    patch = (bug_dir(task["id"]) / "bug_patch.txt").read_text(errors="replace")
    err = runtime.apply_patch(patch, Path(workdir) / task["root"])
    if err:
        raise runtime.EnvError(f"reference patch does not apply: {err}")


def run_full_tests(task, workdir, timeout):
    test_files = task["test_files"]
    if not test_files:
        return None
    pytest_based = re.search(r"\b(py\.test|pytest|tox)\b", (bug_dir(task["id"]) / "run_test.sh").read_text())
    if pytest_based:
        cmd = f"python -m pytest -p no:cacheprovider -q --tb=no --junitxml=/work/.full.xml {' '.join(test_files)}"
    else:
        modules = " ".join(t.removesuffix("/__init__.py").removesuffix(".py").replace("/", ".") for t in test_files)
        cmd = f"python -m unittest -v {modules}"
    junit = Path(workdir) / ".full.xml"
    code, out, timed_out = runtime.docker_run(_shell_prelude(task) + cmd, {str(workdir): "/work"}, timeout)
    if timed_out:
        return None
    if pytest_based:
        if not junit.exists():
            return None
        cases = list(ET.parse(junit).getroot().iter("testcase"))
        failing = [f"{c.get('classname')}::{c.get('name')}" for c in cases
                   if c.find("failure") is not None or c.find("error") is not None]
        return {"total": len(cases), "failing": sorted(failing)}
    ran = re.search(r"^Ran (\d+) tests?", out, re.M)
    if not ran:
        return None
    failing = [f"{cls}.{name}" for _, name, cls in re.findall(r"^(FAIL|ERROR): (\S+) \(([^)]+)\)", out, re.M)]
    return {"total": int(ran.group(1)), "failing": sorted(set(failing))}


def extra_check(task, cand_dir, ref_dir, timeout, seed):
    ref = runtime.cached(runtime.CACHE / "baseline" / NAME / f"{task['id']}.full.json",
                         lambda: run_full_tests(task, ref_dir, timeout))
    cand = run_full_tests(task, cand_dir, timeout)
    if ref is None or cand is None or ref["total"] == 0:
        return "UNVERIFIED", {"reason": "held-out test run unavailable (no test files, error or timeout)", "checked": False}
    regressions = sorted(set(cand["failing"]) - set(ref["failing"]))
    if regressions:
        return "INCORRECT", {"reason": "tests passing with the reference fix fail with this patch",
                             "regressions": regressions, "held_out_tests": cand["total"]}
    return "UNVERIFIED", {"reason": f"no regressions in {cand['total']} tests of the bug's test files "
                                    "(necessary, not sufficient, for correctness)"}
