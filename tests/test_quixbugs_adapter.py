import json
import subprocess
import sys

import pytest

import runtime
from datasets import quixbugs, quixbugs_fuzz as fuzz

REF = quixbugs.REPO / "correct_python_programs"
BUGGY = quixbugs.REPO / "python_programs"
FUZZ = runtime.ROOT / "src" / "datasets" / "quixbugs_fuzz.py"


def test_every_non_graph_program_has_a_generator():
    assert set(fuzz.GENERATORS) | quixbugs.GRAPH_PROGRAMS == set(quixbugs.list_tasks())


def test_property_checkers_accept_any_valid_answer():
    assert fuzz.CHECKERS["find_in_sorted"]([[1, 5, 5, 7], 5], 2, 1)
    assert not fuzz.CHECKERS["find_in_sorted"]([[1, 5, 5, 7], 5], 2, 3)
    assert fuzz.CHECKERS["longest_common_subsequence"](["abc", "acb"], "ab", "ac")
    assert fuzz.CHECKERS["powerset"]([["a", "b"]], [[], ["b"], ["a"], ["a", "b"]], [["a", "b"], [], ["a"], ["b"]])


def fuzz_run(name, candidate):
    out = subprocess.run([sys.executable, str(FUZZ), name, str(candidate), str(REF / f"{name}.py"), "1", "50"],
                         capture_output=True, text=True, timeout=120).stdout
    return json.loads(out.strip().splitlines()[-1])


@pytest.mark.parametrize("name", ["quicksort", "kth", "to_base"])
def test_differential_testing_separates_reference_and_buggy(name):
    assert fuzz_run(name, REF / f"{name}.py")["counterexamples"] == []
    assert fuzz_run(name, BUGGY / f"{name}.py")["counterexamples"]


def test_prepared_workspace_excludes_reference_programs(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "CACHE", tmp_path)
    task = quixbugs.prepare("gcd", 10)
    assert not (tmp_path / "quixbugs" / "gcd" / "correct_python_programs").exists()
    assert task["files"] == ["python_programs/gcd.py"]
