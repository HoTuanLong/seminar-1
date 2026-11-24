#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

QUIXBUGS_COMMIT=4257f44b0ff1181dedaedee6a447e133219fcebf
BUGSINPY_COMMIT=11c5f1eea954a42132cfd06bf257766a7963e0fd
DEFECTS4J_COMMIT=8c16da8230843cdc918eaf4ddb449637f02b83c6   # Defects4J 3.0.1

die() { echo "setup.sh: $*" >&2; exit 1; }
command -v git >/dev/null || die "git not found"
command -v python3 >/dev/null || die "python3 not found"
command -v docker >/dev/null || die "docker not found"
docker compose version >/dev/null 2>&1 || die "Docker Compose v2 ('docker compose') not available"
docker info >/dev/null 2>&1 || die "Docker daemon is not running"

clone() {
  [ -d "benchmarks/$1/.git" ] || git clone "$2" "benchmarks/$1"
  git -C "benchmarks/$1" cat-file -e "$3^{commit}" 2>/dev/null || git -C "benchmarks/$1" fetch -q origin "$3"
  git -C "benchmarks/$1" checkout -q "$3" || die "cannot check out $1 at $3"
}

echo "== Benchmark repositories"
mkdir -p benchmarks cache/pip work results  # create as the host user before Docker mounts cache/pip
clone QuixBugs https://github.com/jkoppel/QuixBugs "$QUIXBUGS_COMMIT"
clone BugsInPy https://github.com/soarsmu/BugsInPy "$BUGSINPY_COMMIT"
clone defects4j https://github.com/rjust/defects4j "$DEFECTS4J_COMMIT"

echo "== Docker image (apr-benchmark:latest)"
docker compose build prepare

if [ ! -e benchmarks/defects4j/framework/lib/analyzer.jar ]; then
  echo "== Defects4J init (downloads project repositories, ~2 GB)"
  docker compose run --rm -T prepare bash -c 'cd /benchmarks/defects4j && ./init.sh'
fi

echo "== Host Python environment (.venv, for running the unit tests)"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt

echo "== Runtime checks (inside the sandbox)"
docker compose run --rm -T sandbox bash -c '
  set -e
  java -version 2>&1 | head -1
  python3 -m pytest --version
  for v in /opt/py/*; do echo "BugsInPy python: $($v/bin/python3 --version)"; done
  echo "Defects4J projects: $(defects4j pids | tr "\n" " ")"
  echo "BugsInPy projects: $(ls /benchmarks/BugsInPy/projects | wc -l)"
  echo "QuixBugs programs: $(ls /benchmarks/QuixBugs/python_testcases/test_*.py | wc -l)"'
bash run.sh --dataset all --sample all --dry-run | grep -E '^[a-z0-9]+:'
[ -f .env ] || echo "Next: cp .env.example .env and set LLM_API_KEY / LLM_BASE_URL / LLM_MODEL"
echo "Setup complete."
