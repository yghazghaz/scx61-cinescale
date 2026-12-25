#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

command=${1:-run}
if (($#)); then shift; fi

start_cluster() {
  if ! docker compose build; then
    case "$(docker info --format '{{.Architecture}}')" in
      x86_64|amd64) wheel_platform=manylinux2014_x86_64 ;;
      aarch64|arm64) wheel_platform=manylinux2014_aarch64 ;;
      *) return 1 ;;
    esac
    printf 'Preparing the pinned Linux Python wheels on the host before retrying the build.\n'
    "${PYTHON:-$(command -v python || command -v python3)}" -m pip download --platform "$wheel_platform" --python-version 3.10 \
      --only-binary=:all: --dest .wheelhouse -r requirements.txt
    docker compose build
  fi
  docker compose up -d --no-build --wait --wait-timeout 120
}

case "$command" in
  dashboard) "${PYTHON:-$(command -v python || command -v python3)}" src/dashboard/server.py "$@" ;;
  up) start_cluster ;;
  checkpoint)
    start_cluster
    docker compose exec -T node0 python3 src/distributed/cluster_status.py
    docker compose exec -T node0 python3 src/serial/train.py "$@"
    ;;
  demo)
    start_cluster
    docker compose exec -T node0 python3 src/distributed/cluster_status.py
    docker compose exec -T node0 python3 src/serial/train.py
    docker compose exec -T node0 python3 src/distributed/train_spark.py --mode cluster
    ;;
  status) docker compose exec -T node0 python3 src/distributed/cluster_status.py "$@" ;;
  run) docker compose exec -T node0 python3 src/serial/train.py "$@" ;;
  test) docker compose exec -T node0 python3 tests/test_correctness.py --mode cluster "$@" ;;
  bench) bash benchmarks/run_benchmarks.sh "$@" ;;
  crossover)
    results=${CINESCALE_RESULTS:-benchmarks/crossover_repro.csv}
    datasets=("$@")
    if ((${#datasets[@]} == 0)); then datasets=(100k 1m 2m 10m); fi
    for dataset in "${datasets[@]}"; do
      case "$dataset" in
        100k) ratings=data/raw/100k/u.data ;;
        1m|2m|10m) ratings="data/raw/$dataset/ratings.dat" ;;
        *) printf 'Unsupported crossover dataset: %s\n' "$dataset" >&2; exit 2 ;;
      esac
      for mode in cluster local; do
        workers=1
        if [[ "$mode" == cluster ]]; then workers=5; fi
        docker compose exec -T node0 python3 -u benchmarks/run_benchmarks.py \
          --dataset "$dataset" --ratings "$ratings" --mode "$mode" --workers "$workers" \
          --local-cores 1 --repeats 3 --results "$results"
      done
    done
    docker compose exec -T node0 python3 benchmarks/run_benchmarks.py --summarize --results "$results"
    ;;
  down) docker compose down ;;
  *) printf 'Usage: bash run.sh [dashboard|demo|checkpoint|up|status|run|test|bench|crossover|down]\n' >&2; exit 2 ;;
esac
