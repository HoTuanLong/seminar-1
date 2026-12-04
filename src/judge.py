"""LLM-as-a-judge: label plausible patches as correct / overfitting / unsure against the developer fix.

Each judge sees the buggy code (excerpt), the failing test output, the developer fix and the candidate
patch, and answers in JSON. Verdicts go to results/judge/<judge>/verdicts.jsonl (resumable);
judge_report.py aggregates several judges.

  python3 src/judge.py --env ../.env --judge openai:gpt-4.1-mini --limit 3
  python3 src/judge.py --env ../.env --judge gemini:gemini-2.5-pro --judge openai:gpt-5.4:medium
"""
import argparse
import concurrent.futures as cf
import csv
import difflib
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request

import llm
import runtime

RESULTS = runtime.ROOT / "results"
OUT = RESULTS / "judge"
REF_CACHE = runtime.CACHE / "references"
BENCH = runtime.ROOT / "benchmarks"
DEFAULT_RUNS = ["quixbugs-all-gpt54mini-reasoning", "bugsinpy-100-gpt54mini-reasoning",
                "defects4j-100-gpt54mini-reasoning"]
LABELS = ("correct", "overfitting", "unsure")
EXCERPT_CONTEXT = 60       # lines of buggy code shown around each changed region
FAILURE_CHARS = 4000       # tail of the failing test output shown to the judge

# OpenAI-compatible endpoints; the key is read from the first env var that is set
PROVIDERS = {
    "openai": ("https://api.openai.com/v1", ["OPENAI_API_KEY"]),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", ["GEMINI_API_KEY", "GOOGLE_API_KEY"]),
    "anthropic": ("https://api.anthropic.com/v1", ["ANTHROPIC_API_KEY", "CLAUDE_API_KEY"]),
    "openrouter": ("https://openrouter.ai/api/v1", ["OPENROUTER_API_KEY"]),
    "deepseek": ("https://api.deepseek.com/v1", ["DEEPSEEK_API_KEY"]),
}

# benchmark revisions pinned in setup.sh; references are fetched from there when benchmarks/ is absent
RAW = {
    "quixbugs": "https://raw.githubusercontent.com/jkoppel/QuixBugs/4257f44b0ff1181dedaedee6a447e133219fcebf/",
    "bugsinpy": "https://raw.githubusercontent.com/soarsmu/BugsInPy/11c5f1eea954a42132cfd06bf257766a7963e0fd/",
    "defects4j": "https://raw.githubusercontent.com/rjust/defects4j/8c16da8230843cdc918eaf4ddb449637f02b83c6/",
}

SYSTEM_PROMPT = """You are a senior software engineer reviewing an automatically generated bug fix.
The candidate patch already passes the project's tests. Tests are incomplete, so a patch can pass them and still be wrong.
Decide whether the candidate patch is a correct fix, using the developer's fix as the reference for the intended behavior.

Labels:
- "correct": for every valid input the patched program behaves like the developer-fixed program (it may be written differently), or it fixes the same root cause in an equally valid way without breaking other behavior.
- "overfitting": there is at least one valid input or scenario where the patched program behaves differently from the developer-fixed program in a way that matters (wrong result, exception, missing case, broken behavior elsewhere). You MUST give that concrete input/scenario.
- "unsure": you cannot decide from the information given (e.g. the change is far from the developer fix and depends on code you cannot see). Say what is missing.

Rules: do not label "overfitting" only because the code looks different. Do not label "correct" only because it looks plausible.
Answer with one JSON object and nothing else:
{"label": "correct|overfitting|unsure", "confidence": 0.0-1.0, "root_cause": "<one sentence: what the bug is>",
 "reasoning": "<2-5 sentences comparing the two fixes>", "counterexample": "<concrete input/scenario and the differing behavior, or empty>"}"""


# ---------------------------------------------------------------- reference fixes

def fetch(dataset, rel_path):
    """Read a benchmark file from benchmarks/ if present, else from GitHub (cached)."""
    local = {"quixbugs": BENCH / "QuixBugs", "bugsinpy": BENCH / "BugsInPy", "defects4j": BENCH / "defects4j"}[dataset]
    if (local / rel_path).exists():
        return (local / rel_path).read_text(errors="replace")
    cached = REF_CACHE / dataset / rel_path
    if cached.exists():
        return cached.read_text(errors="replace")
    with urllib.request.urlopen(RAW[dataset] + rel_path, timeout=60) as resp:
        text = resp.read().decode(errors="replace")
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(text)
    return text


def reverse_patch(patch):
    """Swap the direction of a unified diff (Defects4J stores fixed->buggy)."""
    out = []
    for line in patch.splitlines():
        if line.startswith("--- "):
            out.append("+++ " + line[4:])
        elif line.startswith("+++ "):
            out.append("--- " + line[4:])
        elif line.startswith("@@"):
            m = re.match(r"@@ -(\S+) \+(\S+) @@(.*)", line)
            out.append(f"@@ -{m.group(2)} +{m.group(1)} @@{m.group(3)}" if m else line)
        elif line.startswith("-"):
            out.append("+" + line[1:])
        elif line.startswith("+"):
            out.append("-" + line[1:])
        else:
            out.append(line)
    # after swapping, "+++" precedes "---" and "+" lines precede "-" lines: restore the usual order
    fixed, i = [], 0
    while i < len(out):
        if out[i].startswith("+++ ") and i + 1 < len(out) and out[i + 1].startswith("--- "):
            fixed += ["--- a/" + strip_prefix(out[i + 1][4:]), "+++ b/" + strip_prefix(out[i][4:])]
            i += 2
            continue
        if out[i][:1] in "+-" and out[i][:4] not in ("+++ ", "--- "):
            j = i
            while j < len(out) and out[j][:1] in "+-" and out[j][:4] not in ("+++ ", "--- "):
                j += 1
            run = out[i:j]
            fixed += [l for l in run if l.startswith("-")] + [l for l in run if l.startswith("+")]
            i = j
            continue
        fixed.append(out[i])
        i += 1
    return "\n".join(fixed) + "\n"


def strip_prefix(raw):
    raw = raw.split("\t")[0].strip()
    return raw[2:] if raw[:2] in ("a/", "b/") else raw


def split_files(patch):
    """Split a unified diff into {path: text}, dropping git headers."""
    files, current, buf = {}, None, []
    lines = patch.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("--- ") and i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
            if current:
                files[current] = "\n".join(buf) + "\n"
            raw = lines[i + 1][4:].split("\t")[0].strip()
            if raw == "/dev/null":
                raw = line[4:].split("\t")[0].strip()
            current, buf = (raw[2:] if raw[:2] in ("a/", "b/") else raw), [line]
        elif line.startswith("diff --git ") or line.startswith("index "):
            continue
        elif current:
            buf.append(line)
    if current:
        files[current] = "\n".join(buf) + "\n"
    return files


def strip_module_docstring(text):
    # QuixBugs buggy files carry a trailing description docstring that the correct versions lack
    return re.sub(r'\n"""\n.*?\n"""\s*$', "\n", text, flags=re.S)


def reference_patch(dataset, task_id, sources):
    if dataset == "quixbugs":
        path = f"python_programs/{task_id}.py"
        fixed = strip_module_docstring(fetch(dataset, f"correct_python_programs/{task_id}.py")).strip("\n")
        buggy = strip_module_docstring(sources[path]).strip("\n")
        diff = difflib.unified_diff(buggy.splitlines(), fixed.splitlines(), f"a/{path}", f"b/{path}", lineterm="")
        return "\n".join(diff) + "\n"
    if dataset == "bugsinpy":
        project, bug = task_id.rsplit("-", 1)
        patch = fetch(dataset, f"projects/{project}/bugs/{bug}/bug_patch.txt")
    else:
        project, bug = task_id.rsplit("-", 1)
        patch = reverse_patch(fetch(dataset, f"framework/projects/{project}/patches/{bug}.src.patch"))
    # keep only the files the model was allowed to change (drops test-file hunks)
    return "".join(text for path, text in split_files(patch).items() if path in sources)


# ---------------------------------------------------------------- task material

def parse_prompt(prompt_messages):
    user = prompt_messages[-1]["content"]
    sources = {}
    for m in re.finditer(r"^### File: (.+?)\n```\w*\n(.*?)\n```\n(?=\n### |\nAnswer with)", user, re.M | re.S):
        sources[m.group(1)] = m.group(2)
    fail = re.search(r"### Failing test output of the buggy version\n```\n(.*?)\n```", user, re.S)
    return sources, (fail.group(1) if fail else "")


def changed_old_lines(patch):
    """(path, first_line, last_line) of each hunk on the old (buggy) side."""
    spans = []
    for path, text in split_files(patch).items():
        for m in re.finditer(r"^@@ -(\d+)(?:,(\d+))? ", text, re.M):
            start, length = int(m.group(1)), int(m.group(2) or 1)
            spans.append((path, start, start + max(length, 1) - 1))
    return spans


def excerpt(sources, patches):
    """Buggy code with line numbers around every region either patch touches."""
    wanted = {}
    for patch in patches:
        for path, lo, hi in changed_old_lines(patch):
            wanted.setdefault(path, []).append((max(1, lo - EXCERPT_CONTEXT), hi + EXCERPT_CONTEXT))
    parts = []
    for path, content in sources.items():
        lines = content.splitlines()
        ranges = sorted(wanted.get(path) or [(1, len(lines))])
        merged = []
        for lo, hi in ranges:
            if merged and lo <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], hi)
            else:
                merged.append([lo, hi])
        body = []
        for lo, hi in merged:
            if lo > 1:
                body.append("   ...")
            body += [f"{n:5d}  {lines[n - 1]}" for n in range(lo, min(hi, len(lines)) + 1)]
        if merged and merged[-1][1] < len(lines):
            body.append("   ...")
        parts.append(f"### Buggy file: {path}\n```\n" + "\n".join(body) + "\n```")
    return "\n\n".join(parts)


def collect_items(runs, strategies, correctness):
    """One item per distinct (run, task, candidate patch); direct and feedback often share attempt 1."""
    items, seen = [], set()
    for run in runs:
        run_dir = RESULTS / run
        with open(run_dir / "summary.csv") as fh:
            rows = list(csv.DictReader(fh))
        for row in rows:
            if row["status"] != "PASSED" or row["strategy"] not in strategies or row["correctness"] not in correctness:
                continue
            key = (run, row["task_id"], row["patch_path"])
            if key in seen:
                for it in items:
                    if (it["run"], it["task_id"], it["patch_path"]) == key:
                        it["strategies"].append(row["strategy"])
                continue
            seen.add(key)
            items.append({"item_id": f"{run}/{row['task_id']}/{os.path.basename(row['patch_path'])}",
                          "run": run, "dataset": row["dataset"], "task_id": row["task_id"],
                          "patch_path": row["patch_path"], "strategies": [row["strategy"]],
                          "machine_label": row["correctness"]})
    return items


def build_messages(item):
    run_dir = RESULTS / item["run"]
    patch_file = run_dir / item["patch_path"]
    prompt_file = patch_file.with_suffix(".prompt.json")
    sources, failure = parse_prompt(json.loads(prompt_file.read_text()))
    if not sources:
        raise ValueError(f"cannot read buggy sources from {prompt_file}")
    candidate = patch_file.read_text()
    reference = reference_patch(item["dataset"], item["task_id"], sources)
    if not reference.strip():
        raise ValueError("empty developer fix after filtering to the buggy files")
    user = "\n\n".join([
        f"Project: {item['dataset']} bug {item['task_id']}.",
        excerpt(sources, [reference, candidate]),
        f"### Failing test output of the buggy version (tail)\n```\n{runtime.tail(failure, FAILURE_CHARS)}\n```",
        f"### Developer fix (reference)\n```diff\n{reference}```",
        f"### Candidate patch (passes the tests)\n```diff\n{candidate}```",
        "Is the candidate patch a correct fix? Answer with the JSON object only.",
    ])
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}], reference


# ---------------------------------------------------------------- judges

def parse_judge(spec):
    """provider:model[:reasoning_effort]"""
    parts = spec.split(":")
    if len(parts) < 2 or parts[0] not in PROVIDERS:
        raise argparse.ArgumentTypeError(f"expected provider:model[:effort] with provider in {list(PROVIDERS)}")
    provider, model, effort = parts[0], parts[1], (parts[2] if len(parts) > 2 else None)
    base_url, key_vars = PROVIDERS[provider]
    return {"provider": provider, "model": model, "effort": effort, "base_url": base_url, "key_vars": key_vars,
            "name": re.sub(r"[^A-Za-z0-9._-]", "_", f"{provider}-{model}" + (f"-{effort}" if effort else ""))}


def make_client(judge):
    key = next((os.environ[v].strip() for v in judge["key_vars"] if os.environ.get(v, "").strip()), None)
    if not key:
        raise SystemExit(f"{judge['name']}: none of {judge['key_vars']} is set")
    cfg = {"base_url": judge["base_url"], "model": judge["model"], "temperature": 0.0}
    if judge["effort"]:
        cfg["reasoning_effort"] = judge["effort"]
    return llm.Client(cfg, key)


def parse_verdict(text):
    block = re.search(r"\{.*\}", text, re.S)
    if not block:
        raise ValueError("no JSON object in the answer")
    data = json.loads(block.group(0))
    label = str(data.get("label", "")).strip().lower()
    if label not in LABELS:
        raise ValueError(f"unknown label {label!r}")
    try:
        confidence = float(data.get("confidence"))
    except (TypeError, ValueError):
        confidence = None
    return {"label": label, "confidence": confidence, "root_cause": data.get("root_cause", ""),
            "reasoning": data.get("reasoning", ""), "counterexample": data.get("counterexample", "")}


def judge_item(client, judge, item):
    rec = {k: item[k] for k in ("item_id", "run", "dataset", "task_id", "patch_path", "strategies", "machine_label")}
    rec.update(judge=judge["name"], model=judge["model"])
    try:
        messages, reference = build_messages(item)
    except Exception as e:  # missing reference, unreadable prompt
        rec.update(label=None, error=f"input: {type(e).__name__}: {e}")
        return rec
    rec["reference_sha"] = hashlib.sha1(reference.encode()).hexdigest()[:12]
    try:
        text, usage, latency = client.complete(messages)
    except llm.LLMError as e:
        rec.update(label=None, error=f"api: {e}")
        return rec
    rec.update(usage, latency_seconds=round(latency, 2), raw=text)
    try:
        rec.update(parse_verdict(text))
    except (ValueError, json.JSONDecodeError) as e:
        rec.update(label=None, error=f"parse: {e}")
    return rec


def done_ids(path):
    if not path.exists():
        return set()
    ids = set()
    for line in path.read_text().splitlines():
        rec = json.loads(line)
        if rec.get("label"):
            ids.add(rec["item_id"])
    return ids


def main(argv=None):
    p = argparse.ArgumentParser(description="LLM-as-a-judge for plausible patches")
    p.add_argument("--judge", action="append", type=parse_judge, required=True,
                   help="provider:model[:reasoning_effort], repeatable; providers: " + ", ".join(PROVIDERS))
    p.add_argument("--env", default=str(runtime.ROOT / ".env"), help="env file with the API keys")
    p.add_argument("--runs", nargs="+", default=DEFAULT_RUNS, help="run directories under results/")
    p.add_argument("--strategies", nargs="+", default=["direct", "feedback"])
    p.add_argument("--correctness", nargs="+", default=["UNVERIFIED"],
                   help="machine labels to judge; add VERIFIED INCORRECT to calibrate the judges on known answers")
    p.add_argument("--limit", type=int, help="judge only the first N items (smoke test)")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--dry-run", action="store_true", help="build the prompts, call no model")
    args = p.parse_args(argv)
    llm.load_env(args.env)

    items = collect_items(args.runs, set(args.strategies), set(args.correctness))
    if args.limit:
        items = items[:args.limit]
    print(f"{len(items)} patches to judge")
    if args.dry_run:
        for it in items:
            try:
                messages, _ = build_messages(it)
                print(f"  ok   {it['item_id']}  ({len(messages[1]['content'])} chars)")
            except Exception as e:
                print(f"  FAIL {it['item_id']}: {e}")
        return

    for judge in args.judge:
        client = make_client(judge)
        out = OUT / judge["name"] / "verdicts.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        todo = [it for it in items if it["item_id"] not in done_ids(out)]
        print(f"== {judge['name']}: {len(todo)} to do, {len(items) - len(todo)} already judged")
        lock, counts, start = threading.Lock(), {}, time.time()
        with cf.ThreadPoolExecutor(args.workers) as pool, open(out, "a") as fh:
            for rec in pool.map(lambda it: judge_item(client, judge, it), todo):
                with lock:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
                    tag = rec.get("label") or "ERROR"
                    counts[tag] = counts.get(tag, 0) + 1
                    print(f"  {tag:11s} {rec['item_id']}" + (f"  ({rec['error'][:120]})" if rec.get("error") else ""))
        print(f"   {counts}  in {time.time() - start:.0f}s -> {out.relative_to(runtime.ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
