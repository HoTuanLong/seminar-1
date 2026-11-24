import difflib
import subprocess

import pytest

import repair
import runtime
from datasets import quixbugs

pytestmark = pytest.mark.skipif(
    subprocess.run(["docker", "image", "inspect", "apr-benchmark:latest"], capture_output=True).returncode != 0,
    reason="Docker image apr-benchmark:latest not built (run setup.sh)")
CFG = {"timeout": 120, "seed": 42}


def patch_for(task, transform):
    path = task["files"][0]
    old = (quixbugs.REPO / path).read_text()
    new = transform(old)
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{path}", f"b/{path}"))


def evaluate(name, transform, cfg=CFG):
    task = quixbugs.prepare(name, 60)
    return repair.evaluate(quixbugs, task, patch_for(task, transform), cfg, "itest")


def test_reference_fix_is_plausible_and_verified():
    ref = (quixbugs.REPO / "correct_python_programs" / "gcd.py").read_text()
    res = evaluate("gcd", lambda old: ref)
    assert res["status"] == runtime.PASSED and res["correctness"] == "VERIFIED"
    assert "identical" in res["evidence"]["reason"]


def test_different_but_correct_fix_is_verified_by_differential_testing():
    res = evaluate("bitcount", lambda old: old.replace("        n ^= n - 1\n", "        n &= n - 1\n").replace(
        "def bitcount(n):\n", "def bitcount(n):\n    return bin(n).count('1')\n"))
    assert res["status"] == runtime.PASSED and res["correctness"] == "VERIFIED"
    assert res["evidence"]["compared"] > 0 and res["evidence"]["counterexamples"] == []


def test_overfitting_patch_is_plausible_but_incorrect_with_counterexample():
    table = ("    known = {(17, 0): 17, (13, 13): 13, (37, 600): 1, (20, 100): 20, (624129, 2061517): 18913, "
             "(3, 12): 3}\n    return known.get((a, b), 0)\n")
    res = evaluate("gcd", lambda old: old.replace("def gcd(a, b):\n", "def gcd(a, b):\n" + table))
    assert res["status"] == runtime.PASSED and res["correctness"] == "INCORRECT"
    cex = res["evidence"]["counterexamples"][0]
    assert cex["expected"] != cex["actual"]


def test_syntax_error_is_compile_error():
    assert evaluate("gcd", lambda old: old.replace("def gcd(a, b):", "def gcd(a, b)"))["status"] == runtime.COMPILE_ERROR


def test_hanging_patch_times_out():
    res = evaluate("gcd", lambda old: old.replace("def gcd(a, b):\n", "def gcd(a, b):\n    while True: pass\n"),
                   {"timeout": 8, "seed": 1})
    assert res["status"] == runtime.TIMEOUT


def test_failing_patch_and_unappliable_patch():
    assert evaluate("gcd", lambda old: old.replace("gcd(a % b, b)", "gcd(a, b % a)"))["status"] == runtime.FAILED
    task = quixbugs.prepare("gcd", 60)
    bad = patch_for(task, lambda old: old.replace("gcd(a % b, b)", "gcd(b, a % b)")).replace("     if b == 0:", "     if b == 1:")
    assert repair.evaluate(quixbugs, task, bad, CFG, "itest")["status"] == runtime.INVALID_PATCH
