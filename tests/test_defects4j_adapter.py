import runtime
from datasets import defects4j


def run_with_output(monkeypatch, tmp_path, out, code=0):
    monkeypatch.setattr(runtime, "docker_run", lambda script, mounts, timeout: (code, out, False))
    (tmp_path / "repo").mkdir(exist_ok=True)
    return defects4j._test({}, tmp_path, 60, relevant=True)[0]["status"]


def test_failing_count_on_its_own_line(monkeypatch, tmp_path):
    out = "Running ant (run.dev.tests).......... OK\nFailing tests: 0\n"
    assert run_with_output(monkeypatch, tmp_path, out) == runtime.PASSED


def test_failing_count_interleaved_with_progress_line(monkeypatch, tmp_path):
    assert run_with_output(monkeypatch, tmp_path, "Running ant (run.dev.tests)..... Failing tests: 0\nOK\n") \
        == runtime.PASSED
    assert run_with_output(monkeypatch, tmp_path, "Running ant (run.dev.tests)..... Failing tests: 5\nOK\n") \
        == runtime.FAILED


def test_missing_count_is_env_error(monkeypatch, tmp_path):
    assert run_with_output(monkeypatch, tmp_path, "Running ant (run.dev.tests)..... FAIL\n", code=1) \
        == runtime.ENV_ERROR
