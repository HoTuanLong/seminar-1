# LLM-based Automated Program Repair benchmark

Evaluates LLM-generated patches on **QuixBugs**, **BugsInPy** and **Defects4J** with one-shot (`direct`)
and test-feedback (`feedback`) repair.

## Requirements

- Docker with Compose v2 (image is `linux/amd64`; on Apple Silicon enable Rosetta in Docker Desktop)
- git, Python ≥ 3.9
- ~10 GB free disk
- An OpenAI-compatible chat-completions endpoint

## Setup

```bash
bash setup.sh
cp .env.example .env   # set LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_TEMPERATURE
```

## Run

```bash
bash run.sh --dataset QuixBugs --sample 10
bash run.sh --dataset all --sample all --workers 4
bash run.sh --dataset Defects4J --sample all --resume   # continue an interrupted run
```

| Option | Default | Meaning |
|---|---|---|
| `--dataset` | required | `QuixBugs`, `BugsInPy`, `Defects4J`, `all` |
| `--sample` | required | N bugs per dataset, or `all` |
| `--strategy` | `both` | `direct`, `feedback`, `both` |
| `--max-attempts` | 3 | attempts for feedback repair |
| `--seed` | 42 | sampling seed |
| `--workers` | 1 | parallel tasks (2 CPUs, 4 GB RAM each) |
| `--timeout` | 300 | seconds per test run |
| `--model` | `LLM_MODEL` | override the model |
| `--run-id` | timestamp | run directory name |
| `--resume` | off | continue an unfinished run |
| `--dry-run` | off | print selected bugs only |
| `--baseline-only` | off | check environments, no LLM calls |
| `--keep-cache` | off | keep task workspaces |

Results are written to `results/<run_id>/` (`summary.csv`, `report.md`, patches and logs).
Regenerate the report with `python3 src/report.py results/<run_id>`.

## Tests

```bash
.venv/bin/python -m pytest -q tests
```
