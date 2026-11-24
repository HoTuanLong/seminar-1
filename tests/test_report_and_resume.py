import json

import pytest

import main
import report


def row(status, correctness="", checked=False, attempts=1):
    return {"dataset": "quixbugs", "task_id": "x", "strategy": "direct", "attempts": attempts, "status": status,
            "correctness": correctness, "correctness_checked": checked, "duration_seconds": 2.0,
            "input_tokens": 10, "output_tokens": 5}


def test_metric_denominators_exclude_unavailable_tasks():
    rows = [row("PASSED", "VERIFIED", True), row("PASSED", "INCORRECT", True), row("PASSED", "UNVERIFIED", False),
            row("FAILED"), row("INVALID_PATCH"), row("TIMEOUT"),
            row("SKIPPED", attempts=0), row("ENV_ERROR", attempts=0), row("API_ERROR")]
    m = report.metrics(rows, available=40)
    assert m["coverage"] == "9/40 (22.5%)"
    assert m["evaluable"] == 6 and m["unavailable"] == 2 and m["api_error"] == 1
    assert m["plausible"] == "3/6 (50.0%)"
    assert m["verified"] == "1/6 (16.7%)"
    assert m["incorrect_plausible"] == "1/2 (50.0%)"
    assert m["avg_attempts"] == "1.00"


def test_rate_with_zero_denominator():
    assert report.rate(0, 0) == "0/0 (n/a)"


@pytest.fixture
def fake_run(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "RESULTS", tmp_path)
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    calls = []

    def fake_task(adapter, tid, cfg, client, run_dir, log):
        calls.append(tid)
        log({"dataset": adapter.NAME, "task_id": tid, "attempt": 1, "status": "FAILED"})
        return [{"dataset": adapter.NAME, "task_id": tid, "strategy": "direct", "attempts": 1, "status": "FAILED"}]

    monkeypatch.setattr(main.repair, "run_task", fake_task)
    return tmp_path, calls


ARGS = ["--dataset", "quixbugs", "--sample", "3", "--strategy", "direct", "--keep-cache"]


def test_resume_reruns_only_unfinished_tasks_without_duplicates(fake_run):
    results, calls = fake_run
    assert main.main(ARGS) == 0
    run_dir = next(results.iterdir())
    first = list(calls)
    assert len(first) == 3 and json.loads((run_dir / "manifest.json").read_text())["finished"]

    (run_dir / "tasks" / "quixbugs" / f"{first[-1]}.json").unlink()
    manifest = json.loads((run_dir / "manifest.json").read_text())
    manifest["finished"] = False
    (run_dir / "manifest.json").write_text(json.dumps(manifest))

    calls.clear()
    assert main.main(ARGS + ["--resume"]) == 0
    assert calls == [first[-1]]
    attempts = [json.loads(l) for l in (run_dir / "attempts.jsonl").read_text().splitlines()]
    assert sorted(a["task_id"] for a in attempts) == sorted(first)
    assert (run_dir / "summary.csv").read_text().count("\n") == 4 and (run_dir / "report.md").exists()


def test_resume_without_unfinished_run_or_with_ambiguity_fails(fake_run):
    results, _ = fake_run
    with pytest.raises(SystemExit, match="no unfinished run"):
        main.main(ARGS + ["--resume"])
    for run_id in ("r1", "r2"):
        (results / run_id).mkdir()
        m = {"finished": False, "dataset": "quixbugs", "sample": 3, "strategy": "direct", "max_attempts": 3,
             "seed": 42, "timeout": 300}
        (results / run_id / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(SystemExit, match="several unfinished runs"):
        main.main(ARGS + ["--resume"])


def test_missing_api_key_is_reported_before_creating_a_run(fake_run, monkeypatch):
    results, _ = fake_run
    monkeypatch.delenv("LLM_API_KEY")
    monkeypatch.setattr(main.llm, "load_env", lambda path: None)
    with pytest.raises(SystemExit, match="LLM_API_KEY"):
        main.main(ARGS)
    assert not any(results.iterdir())
