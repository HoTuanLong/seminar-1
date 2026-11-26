import base64
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

RETRIABLE_HTTP = {408, 409, 429, 500, 502, 503, 504}
MAX_RETRIES = 5
REQUEST_TIMEOUT = 600

SYSTEM_PROMPT = ("You are an expert software engineer who fixes bugs. "
                 "You answer with a single unified diff and nothing else.")


class LLMError(Exception):
    pass


def load_env(path):
    path = Path(path)
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def config_from_env(model=None):
    cfg = {"base_url": os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
           "model": model or os.environ.get("LLM_MODEL", ""),
           "temperature": float(os.environ.get("LLM_TEMPERATURE", "0")),
           "auth_scheme": os.environ.get("LLM_AUTH_SCHEME", "Bearer")}
    if os.environ.get("LLM_MAX_TOKENS"):
        cfg["max_tokens"] = int(os.environ["LLM_MAX_TOKENS"])
    if os.environ.get("LLM_REASONING_EFFORT"):
        cfg["reasoning_effort"] = os.environ["LLM_REASONING_EFFORT"]
    return cfg


class Client:
    def __init__(self, cfg, api_key):
        self.cfg, self._key = cfg, api_key

    def complete(self, messages):
        body = {"model": self.cfg["model"], "messages": messages}
        if self.cfg.get("reasoning_effort"):
            # reasoning models reject a non-default temperature, so it is not sent
            body["reasoning_effort"] = self.cfg["reasoning_effort"]
        else:
            body["temperature"] = self.cfg["temperature"]
        if "max_tokens" in self.cfg:
            body["max_tokens"] = self.cfg["max_tokens"]
        scheme = self.cfg.get("auth_scheme", "Bearer")
        # Basic: LLM_API_KEY holds "user:password" (e.g. an authenticating gateway proxy)
        token = base64.b64encode(self._key.encode()).decode() if scheme.lower() == "basic" else self._key
        request = urllib.request.Request(
            self.cfg["base_url"] + "/chat/completions", data=json.dumps(body).encode(),
            headers={"Authorization": f"{scheme} {token}", "Content-Type": "application/json"})
        last_error = ""
        for attempt in range(MAX_RETRIES):
            start = time.time()
            try:
                with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as resp:
                    data = json.loads(resp.read())
                text = data["choices"][0]["message"].get("content") or ""
                usage = data.get("usage") or {}
                return text, {"input_tokens": usage.get("prompt_tokens"),
                              "output_tokens": usage.get("completion_tokens")}, time.time() - start
            except urllib.error.HTTPError as e:
                last_error = f"HTTP {e.code}: {e.read()[:500].decode(errors='replace')}"
                if e.code not in RETRIABLE_HTTP:
                    break
                delay = float(e.headers.get("Retry-After") or 0) or min(60, 2 ** (attempt + 1))
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last_error, delay = f"{type(e).__name__}: {e}", min(60, 2 ** (attempt + 1))
            except (KeyError, IndexError, json.JSONDecodeError) as e:
                last_error = f"unexpected response format: {e}"
                break
            if attempt < MAX_RETRIES - 1:
                time.sleep(delay)
        raise LLMError(last_error)


def build_messages(task, sources, failure, previous=None):
    lang = task["language"]
    parts = [f"Fix the bug in this {lang} project ({task['dataset']} task {task['id']}).",
             "The bug is in the file(s) below. Modify only these files:"]
    parts += [f"- {path}" for path in sources]
    parts.append("Do not modify tests or any other file. Keep existing public APIs and unrelated behavior.")
    for path, content in sources.items():
        parts.append(f"\n### File: {path}\n```{lang}\n{content}\n```")
    if failure:
        parts.append(f"\n### Failing test output of the buggy version\n```\n{failure}\n```")
    if previous:
        parts.append(f"\n### Your previous patch\n```diff\n{previous['patch'] or '(no valid diff)'}\n```")
        parts.append(f"\n### Result of the previous patch: {previous['status']}\n```\n{previous['feedback']}\n```")
        parts.append("Write a new patch against the ORIGINAL code shown above (not on top of the previous patch).")
    parts.append("\nAnswer with one unified diff in a ```diff code block. Use paths relative to the project root "
                 "with a/ and b/ prefixes (--- a/path, +++ b/path), and copy unchanged context lines exactly. "
                 "Every hunk header must give line numbers, e.g. @@ -12,7 +12,8 @@ (a bare @@ is invalid). "
                 "Use the standard `git apply` format only: no '*** Begin Patch' / '*** End Patch' or other wrappers.")
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": "\n".join(parts)}]


def extract_patch(text):
    block = re.search(r"```(?:diff|patch)[^\n]*\n(.*?)```", text, re.S)
    if block:
        patch = block.group(1)
    else:
        start = re.search(r"^(diff --git |--- a/)", text, re.M)
        patch = text[start.start():] if start else ""
    # drop apply_patch-style wrapper lines some models add around a unified diff; they carry no changes
    patch = "\n".join(line for line in patch.split("\n")
                      if line.strip() not in ("*** Begin Patch", "*** End Patch")).strip("\n")
    return patch + "\n" if patch else ""
