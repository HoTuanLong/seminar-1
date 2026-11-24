import json
import types

import pytest

import llm
import repair
import runtime

FILE = "m.py"


def diff(new_line):
    return f"```diff\n--- a/{FILE}\n+++ b/{FILE}\n@@ -1,2 +1,2 @@\n def f():\n-    return 0\n+    {new_line}\n```"


class FakeClient:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def complete(self, messages):
        self.calls.append(messages)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item, {"input_tokens": 10, "output_tokens": 5}, 0.1


def fake_adapter(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    (base / FILE).write_text("def f():\n    return 0\n")

    def run_tests(task, ws, timeout):
        body = (ws / FILE).read_text()
        status = {"return 1": runtime.PASSED, "loop": runtime.TIMEOUT, "syntax(": runtime.COMPILE_ERROR}
        st = next((v for k, v in status.items() if k in body), runtime.FAILED)
        return {"status": st, "tests_passed": int(st == runtime.PASSED), "tests_failed": int(st != runtime.PASSED),
                "output": f"result {st}", "feedback": f"feedback {st}"}

    return types.SimpleNamespace(
        NAME="fake", prepare=lambda tid, timeout: {"dataset": "fake", "id": tid, "base": str(base), "root": "",
                                                    "files": [FILE], "language": "python"},
        run_tests=run_tests, apply_reference=lambda task, ws: (ws / FILE).write_text("def f():\n    return 1\n"),
        extra_check=lambda *a: ("UNVERIFIED", {"reason": "none"}))


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(runtime, "WORK", tmp_path / "work")
    return tmp_path


def run(env, strategy, responses, max_attempts=3):
    client, log = FakeClient(responses), []
    cfg = {"strategy": strategy, "max_attempts": max_attempts, "seed": 1, "timeout": 10}
    rows = repair.run_task(fake_adapter(env), "t1", cfg, client, env / "run", log.append)
    return {r["strategy"]: r for r in rows}, log, client


def test_direct_makes_exactly_one_attempt(env):
    rows, log, client = run(env, "direct", [diff("return 2")])
    assert rows["direct"]["attempts"] == 1 and rows["direct"]["status"] == runtime.FAILED
    assert len(client.calls) == 1 and len(log) == 1


def test_feedback_stops_at_first_pass_and_sends_feedback(env):
    rows, log, client = run(env, "feedback", [diff("return 2"), diff("return 1"), diff("return 3")])
    assert rows["feedback"]["attempts"] == 2 and rows["feedback"]["status"] == runtime.PASSED
    second_prompt = client.calls[1][1]["content"]
    assert "Result of the previous patch: FAILED" in second_prompt and "return 2" in second_prompt


def test_feedback_respects_max_attempts_and_handles_invalid_and_timeout(env):
    rows, log, client = run(env, "feedback", ["no diff here", diff("loop"), diff("syntax(")], max_attempts=3)
    assert [r["status"] for r in log] == [runtime.INVALID_PATCH, runtime.TIMEOUT, runtime.COMPILE_ERROR]
    assert rows["feedback"]["attempts"] == 3 and rows["feedback"]["status"] == runtime.COMPILE_ERROR
    assert "exceeded 10 s" in client.calls[2][1]["content"]


def test_both_shares_the_first_attempt(env):
    rows, log, client = run(env, "both", [diff("return 2"), diff("return 1")])
    assert rows["direct"]["attempts"] == 1 and rows["direct"]["status"] == runtime.FAILED
    assert rows["feedback"]["attempts"] == 2 and rows["feedback"]["status"] == runtime.PASSED
    assert len(client.calls) == 2
    assert log[0]["strategy"] == "direct+feedback" and log[1]["strategy"] == "feedback"
    assert rows["feedback"]["input_tokens"] == 20


def test_api_error_stops_feedback(env):
    rows, log, client = run(env, "feedback", [llm.LLMError("HTTP 401")])
    assert rows["feedback"]["status"] == runtime.API_ERROR and rows["feedback"]["attempts"] == 1


def test_plausible_patch_identical_to_reference_is_verified(env):
    rows, log, _ = run(env, "direct", [diff("return 1")])
    assert rows["direct"]["correctness"] == "VERIFIED"


def test_unreproducible_bug_is_skipped_without_llm_calls(env, monkeypatch):
    adapter = fake_adapter(env)
    (env / "base" / FILE).write_text("def f():\n    return 1\n")
    client = FakeClient([])
    rows = repair.run_task(adapter, "t1", {"strategy": "both", "max_attempts": 3, "seed": 1, "timeout": 10},
                           client, env / "run", lambda r: None)
    assert {r["status"] for r in rows} == {runtime.SKIPPED} and not client.calls


def test_prompt_contains_buggy_code_but_never_the_reference(env):
    _, _, client = run(env, "direct", [diff("return 2")])
    prompt = json.dumps(client.calls[0])
    assert "return 0" in prompt and "return 1" not in prompt
