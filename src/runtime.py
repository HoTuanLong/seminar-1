import json
import os
import shutil
import subprocess
import sys
import threading
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPOSE = ROOT / "compose.yaml"
CACHE = ROOT / "cache"
WORK = ROOT / "work"

PASSED, FAILED, COMPILE_ERROR, INVALID_PATCH = "PASSED", "FAILED", "COMPILE_ERROR", "INVALID_PATCH"
TIMEOUT, ENV_ERROR, API_ERROR, SKIPPED = "TIMEOUT", "ENV_ERROR", "API_ERROR", "SKIPPED"
COMPILE_EXIT = 90  # exit code for compile/syntax errors

_active = set()
_active_lock = threading.Lock()


class EnvError(Exception):
    pass


class Unavailable(Exception):
    pass


def cached(path, compute):
    path = Path(path)
    if path.exists():
        return json.loads(path.read_text())
    value = compute()
    if value is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=1))
    return value


def docker_run(script, mounts, timeout, network=False, env=None):
    name = f"apr-{uuid.uuid4().hex[:12]}"
    cmd = ["docker", "compose", "-f", str(COMPOSE), "run", "--rm", "-T", "--name", name]
    for host, target in mounts.items():
        cmd += ["-v", f"{host}:{target}"]
    for key, value in (env or {}).items():
        cmd += ["-e", f"{key}={value}"]
    cmd += ["prepare" if network else "sandbox", "bash", "-c", script]
    # The LLM key must never reach Docker or the code under test.
    host_env = {k: v for k, v in os.environ.items() if not k.startswith("LLM_")}
    host_env.update(HOST_UID=str(os.getuid()), HOST_GID=str(os.getgid()))
    with _active_lock:
        _active.add(name)
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=timeout, env=host_env)
        return proc.returncode, proc.stdout.decode(errors="replace"), False
    except subprocess.TimeoutExpired as e:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        return -1, (e.stdout or b"").decode(errors="replace"), True
    finally:
        with _active_lock:
            _active.discard(name)


def kill_all():
    with _active_lock:
        names = list(_active)
    for name in names:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)


def copy_tree(src, dst):
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    flags = "-cpR" if sys.platform == "darwin" else "-a"
    subprocess.run(["cp", flags, str(src), str(dst)], check=True, capture_output=True)


def fresh_workspace(task, label):
    dst = WORK / f"{task['dataset']}__{task['id']}__{label}__{uuid.uuid4().hex[:8]}"
    copy_tree(task["base"], dst)
    return dst


def remove_tree(path):
    shutil.rmtree(path, ignore_errors=True)


def git_commit(path):
    proc = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True)
    return proc.stdout.strip() or "unknown"


def tail(text, limit=3000):
    return text if len(text) <= limit else "...[truncated]...\n" + text[-limit:]



def patch_paths(patch):
    lines = patch.splitlines()
    raws = []
    for line, nxt in zip(lines, lines[1:]):
        if line.startswith("--- ") and nxt.startswith("+++ "):
            raws += [line[4:].split("\t")[0].strip(), nxt[4:].split("\t")[0].strip()]
    paths = []
    for raw in raws:
        if raw == "/dev/null":
            paths.append(raw)
        elif raw[:2] in ("a/", "b/"):
            paths.append(raw[2:])
        else:
            paths.append(None)
    return paths


def validate_patch(patch, allowed_files):
    if not patch or not patch.strip():
        return "no unified diff found in the model response"
    paths = patch_paths(patch)
    if not paths or "@@" not in patch:
        return "malformed diff: missing ---/+++ headers or @@ hunks"
    for p in paths:
        if p is None:
            return "paths must be prefixed with a/ and b/"
        if p == "/dev/null":
            return "creating or deleting files is not allowed"
        if p.startswith("/") or ".." in Path(p).parts:
            return f"illegal path: {p}"
        if p not in allowed_files:
            return f"file not allowed to be modified: {p}"
    return None


def apply_patch(patch, repo_dir, reverse=False):
    patch_file = Path(repo_dir).parent / f".candidate-{uuid.uuid4().hex[:8]}.patch"
    patch = match_line_endings(patch if patch.endswith("\n") else patch + "\n", repo_dir)
    with open(patch_file, "w", newline="") as f:  # keep any \r\n written by match_line_endings
        f.write(patch)
    # stop git from finding a repository above the workspace
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(Path(repo_dir).parent))
    # --recount tolerates wrong @@ line counts, a common LLM mistake
    args = ["git", "apply", "--recount", "--whitespace=nowarn"] + (["-R"] if reverse else [])
    try:
        for extra in (["--check"], []):
            proc = subprocess.run(args + extra + [str(patch_file)], cwd=repo_dir,
                                  capture_output=True, text=True, env=env)
            if proc.returncode != 0:
                return proc.stderr.strip() or "git apply failed"
        return None
    finally:
        patch_file.unlink(missing_ok=True)


def match_line_endings(patch, repo_dir):
    """Give hunk lines CRLF endings for target files that use CRLF.

    Sources reach the model (and patches are read) through universal newlines, so diffs come
    back with LF; git apply would then reject every hunk of a CRLF file (e.g. Defects4J Chart)."""
    lines = [line.rstrip("\r") for line in patch.split("\n")[:-1]]
    out, crlf, header = [], False, 0
    for i, line in enumerate(lines):
        if header == 0 and line.startswith("--- ") and i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
            header = 2  # this line and the +++ line are file headers
            path = line[4:].split("\t")[0].strip()
            if path == "/dev/null":
                path = lines[i + 1][4:].split("\t")[0].strip()
            target = Path(repo_dir) / path[2:] if path[:2] in ("a/", "b/") else None
            crlf = bool(target and target.is_file() and b"\r\n" in target.read_bytes())
        if header:
            header -= 1
            out.append(line + "\n")
        elif crlf and (line[:1] in (" ", "+", "-") or line == ""):
            out.append(line + "\r\n")
        else:
            out.append(line + "\n")
    return "".join(out)


def normalized(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


def same_files(dir_a, dir_b, files):
    return all(normalized((Path(dir_a) / f).read_text(errors="replace")) ==
               normalized((Path(dir_b) / f).read_text(errors="replace")) for f in files)
