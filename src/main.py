import argparse
import concurrent.futures as cf
import datetime
import json
import os
import random
import sys
import threading

import llm
import repair
import report
import runtime
from datasets import bugsinpy, defects4j, quixbugs

ADAPTERS = {"quixbugs": quixbugs, "bugsinpy": bugsinpy, "defects4j": defects4j}
RESULTS = runtime.ROOT / "results"
# a resumed run must match these
RUN_KEYS = ("dataset", "sample", "strategy", "max_attempts", "seed", "timeout")


def sample_arg(value):
    if value.lower() == "all":
        return "all"
    if value.isdigit() and int(value) > 0:
        return int(value)
    raise argparse.ArgumentTypeError("must be a positive integer or 'all'")


def positive_int(value):
    if not value.isdigit() or int(value) <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return int(value)


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="run.sh", description="LLM-based program repair on QuixBugs, BugsInPy, Defects4J")
    p.add_argument("--dataset", required=True, type=str.lower, choices=[*ADAPTERS, "all"],
                   help="QuixBugs, BugsInPy, Defects4J or all (case-insensitive)")
    p.add_argument("--sample", required=True, type=sample_arg, help="N bugs per dataset, or 'all'")
    p.add_argument("--strategy", default="both", type=str.lower, choices=["direct", "feedback", "both"])
    p.add_argument("--max-attempts", default=3, type=positive_int, help="LLM attempts for feedback repair")
    p.add_argument("--seed", default=42, type=int)
    p.add_argument("--workers", default=1, type=positive_int)
    p.add_argument("--timeout", default=300, type=positive_int, help="seconds per test execution")
    p.add_argument("--dry-run", action="store_true", help="show selected tasks, no LLM calls")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--run-id")
    p.add_argument("--model", help="override LLM_MODEL from .env")
    p.add_argument("--baseline-only", action="store_true",
                   help="only prepare tasks and check buggy-fails / reference-passes (no LLM)")
    p.add_argument("--keep-cache", action="store_true", help="keep prepared task workspaces after completion")
    return p.parse_args(argv)


def select_tasks(task_ids, sample, seed):
    ids = sorted(task_ids)
    if sample == "all":
        return ids
    if sample > len(ids):
        raise ValueError(f"--sample {sample} exceeds the {len(ids)} available tasks")
    return sorted(random.Random(seed).sample(ids, sample))


def datasets_for(name):
    return list(ADAPTERS) if name == "all" else [name]


def build_manifest(args, run_id, llm_cfg):
    benchmarks = {}
    for name in datasets_for(args.dataset):
        adapter = ADAPTERS[name]
        available = adapter.list_tasks()
        benchmarks[name] = {"commit": adapter.version(), "available_tasks": len(available),
                            "fault_localization": adapter.FL_NOTE,
                            "selected": select_tasks(available, args.sample, args.seed)}
    return {"run_id": run_id, "created": datetime.datetime.now().isoformat(timespec="seconds"),
            **{k: getattr(args, k) for k in RUN_KEYS}, "workers": args.workers, "llm": llm_cfg,
            "benchmarks": benchmarks, "finished": False}


def find_resumable(args):
    if args.run_id:
        path = RESULTS / args.run_id / "manifest.json"
        if not path.exists():
            sys.exit(f"error: run '{args.run_id}' not found in {RESULTS}")
        return path.parent
    candidates = []
    for path in sorted(RESULTS.glob("*/manifest.json")):
        m = json.loads(path.read_text())
        if not m["finished"] and all(m.get(k) == getattr(args, k) for k in RUN_KEYS):
            candidates.append(path.parent)
    if not candidates:
        sys.exit("error: no unfinished run matches these arguments; start a new run or pass --run-id")
    if len(candidates) > 1:
        names = ", ".join(c.name for c in candidates)
        sys.exit(f"error: several unfinished runs match ({names}); choose one with --run-id")
    return candidates[0]


def task_file(run_dir, dataset, task_id):
    return run_dir / "tasks" / dataset / f"{task_id}.json"


def drop_partial_attempts(run_dir):
    path = run_dir / "attempts.jsonl"
    if not path.exists():
        return
    records = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    kept = [r for r in records if task_file(run_dir, r["dataset"], r["task_id"]).exists()]
    path.write_text("".join(json.dumps(r) + "\n" for r in kept))


def run_baselines(args, manifest):
    cfg = {"timeout": args.timeout}
    jobs = [(name, tid) for name, info in manifest["benchmarks"].items() for tid in info["selected"]]

    def check(name, tid):
        adapter = ADAPTERS[name]
        try:
            task = adapter.prepare(tid, args.timeout)
        except (runtime.EnvError, runtime.Unavailable) as e:
            return f"{type(e).__name__}: {str(e).splitlines()[0][:150]}"
        base = repair.baseline(adapter, task, cfg)
        return f"buggy={base['buggy_status']} reference={base['reference_status']} " + \
            ("OK" if not base["reason"] else f"NOT EVALUABLE: {base['reason']}")

    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(check, name, tid): (name, tid) for name, tid in jobs}
        for future in cf.as_completed(futures):
            name, tid = futures[future]
            print(f"{name} {tid}: {future.result()}", flush=True)
    return 0


def main(argv=None):
    args = parse_args(argv)
    llm.load_env(runtime.ROOT / ".env")
    llm_cfg = llm.config_from_env(args.model)
    try:
        manifest = build_manifest(args, args.run_id or "", llm_cfg)
    except ValueError as e:
        sys.exit(f"error: {e}")

    if args.dry_run:
        for name, info in manifest["benchmarks"].items():
            print(f"{name}: {len(info['selected'])}/{info['available_tasks']} tasks (commit {info['commit'][:10]})")
            print("  " + " ".join(info["selected"]))
        print(f"strategy={args.strategy} max_attempts={args.max_attempts} seed={args.seed} "
              f"model={llm_cfg['model'] or '(unset)'} -- dry run, nothing executed")
        return 0

    if args.baseline_only:
        return run_baselines(args, manifest)

    if args.resume:
        run_dir = find_resumable(args)
        manifest = json.loads((run_dir / "manifest.json").read_text())
        if args.model and args.model != manifest["llm"]["model"]:
            sys.exit(f"error: run {run_dir.name} used model {manifest['llm']['model']}")
        llm_cfg = manifest["llm"]
        drop_partial_attempts(run_dir)
        print(f"Resuming run {run_dir.name}")
    else:
        if not os.environ.get("LLM_API_KEY") or not llm_cfg["model"]:
            sys.exit("error: set LLM_API_KEY and LLM_MODEL in .env (or pass --model); see .env.example")
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        run_id = args.run_id or f"{stamp}-{args.dataset}-{args.sample}-{args.strategy}"
        run_dir = RESULTS / run_id
        if run_dir.exists():
            sys.exit(f"error: {run_dir} already exists (use --resume)")
        manifest["run_id"] = run_id
        run_dir.mkdir(parents=True)
        (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=1))
        print(f"Run {run_id} -> {run_dir}")

    if not os.environ.get("LLM_API_KEY"):
        sys.exit("error: LLM_API_KEY is not set (.env)")
    client = llm.Client(llm_cfg, os.environ["LLM_API_KEY"])
    cfg = {k: manifest[k] for k in ("strategy", "max_attempts", "seed", "timeout")}

    jobs = [(name, tid) for name, info in manifest["benchmarks"].items() for tid in info["selected"]
            if not task_file(run_dir, name, tid).exists()]
    total = sum(len(info["selected"]) for info in manifest["benchmarks"].values())
    print(f"{total - len(jobs)}/{total} tasks already done, {len(jobs)} to run with {args.workers} worker(s)")

    lock = threading.Lock()
    stopping = threading.Event()  # set on Ctrl-C: interrupted tasks must not be saved

    def log_attempt(record):
        with lock, open(run_dir / "attempts.jsonl", "a") as f:
            f.write(json.dumps(record, default=repr) + "\n")

    def run_one(name, tid):
        rows = repair.run_task(ADAPTERS[name], tid, cfg, client, run_dir, log_attempt)
        if stopping.is_set():
            return []
        path = task_file(run_dir, name, tid)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, indent=1))
        tmp.replace(path)  # atomic: a task is done only when its file exists
        if not args.keep_cache:
            runtime.remove_tree(runtime.CACHE / name / tid)
        return rows

    pool = cf.ThreadPoolExecutor(max_workers=args.workers)
    try:
        futures = {pool.submit(run_one, name, tid): (name, tid) for name, tid in jobs}
        for done, future in enumerate(cf.as_completed(futures), 1):
            name, tid = futures[future]
            try:
                statuses = ", ".join(f"{r['strategy']}={r['status']}" for r in future.result())
            except Exception as e:
                statuses = f"CRASHED: {type(e).__name__}: {e}"
            print(f"[{done}/{len(jobs)}] {name} {tid}: {statuses}", flush=True)
    except KeyboardInterrupt:
        stopping.set()
        print("\nInterrupted: stopping workers; finished tasks are saved, rerun with --resume", flush=True)
        pool.shutdown(wait=False, cancel_futures=True)
        runtime.kill_all()
        return 130
    pool.shutdown()

    manifest["finished"] = all(task_file(run_dir, name, tid).exists()
                               for name, info in manifest["benchmarks"].items() for tid in info["selected"])
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=1))
    report.write_reports(run_dir)
    print(f"Reports: {run_dir / 'summary.csv'}, {run_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
