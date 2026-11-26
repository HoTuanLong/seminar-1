import io
import json
import subprocess
import urllib.error

import pytest

import llm
import runtime

CFG = {"base_url": "http://llm.test/v1", "model": "m", "temperature": 0}
OK_BODY = {"choices": [{"message": {"content": "hi"}}], "usage": {"prompt_tokens": 7, "completion_tokens": 3}}


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(code):
    return urllib.error.HTTPError("http://llm.test", code, "err", {}, io.BytesIO(b"rate limited"))


def test_client_retries_rate_limits_and_reports_usage(monkeypatch):
    replies = [http_error(429), urllib.error.URLError("reset"), Resp(json.dumps(OK_BODY).encode())]
    seen = []

    def fake_urlopen(request, timeout):
        seen.append(request)
        item = replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    text, usage, latency = llm.Client(CFG, "secret").complete([{"role": "user", "content": "x"}])
    assert text == "hi" and usage == {"input_tokens": 7, "output_tokens": 3} and len(seen) == 3
    assert json.loads(seen[0].data)["model"] == "m"


def test_reasoning_effort_replaces_temperature(monkeypatch):
    seen = []
    monkeypatch.setattr(llm.urllib.request, "urlopen",
                        lambda r, timeout: seen.append(json.loads(r.data)) or Resp(json.dumps(OK_BODY).encode()))
    llm.Client(dict(CFG, reasoning_effort="medium"), "secret").complete([])
    llm.Client(CFG, "secret").complete([])
    assert seen[0]["reasoning_effort"] == "medium" and "temperature" not in seen[0]
    assert seen[1]["temperature"] == 0 and "reasoning_effort" not in seen[1]


def test_client_does_not_retry_auth_errors(monkeypatch):
    calls = []
    monkeypatch.setattr(llm.urllib.request, "urlopen", lambda r, timeout: calls.append(1) or (_ for _ in ()).throw(http_error(401)))
    with pytest.raises(llm.LLMError, match="HTTP 401"):
        llm.Client(CFG, "secret").complete([])
    assert len(calls) == 1


def test_load_env_does_not_override_existing(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("# c\nLLM_MODEL=from-file\nLLM_TEMPERATURE='0.2'\n")
    monkeypatch.setenv("LLM_MODEL", "from-env")
    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)
    llm.load_env(tmp_path / ".env")
    assert llm.config_from_env()["model"] == "from-env" and llm.config_from_env()["temperature"] == 0.2
    assert llm.config_from_env("cli")["model"] == "cli"


def test_docker_runs_never_receive_the_api_key(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "secret")
    captured = {}

    def fake_run(cmd, **kw):
        captured.update(cmd=cmd, env=kw["env"])
        return subprocess.CompletedProcess(cmd, 0, b"out")

    monkeypatch.setattr(runtime.subprocess, "run", fake_run)
    assert runtime.docker_run("echo", {"/h": "/work"}, 5) == (0, "out", False)
    assert "LLM_API_KEY" not in captured["env"] and "secret" not in " ".join(captured["cmd"])
    assert "sandbox" in captured["cmd"]


def test_docker_timeout_removes_container(monkeypatch):
    cmds = []

    def fake_run(cmd, **kw):
        cmds.append(cmd)
        if cmd[1] == "compose":
            raise subprocess.TimeoutExpired(cmd, 1, output=b"partial")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(runtime.subprocess, "run", fake_run)
    code, out, timed_out = runtime.docker_run("sleep 99", {}, 1)
    assert timed_out and out == "partial" and cmds[1][:3] == ["docker", "rm", "-f"]
