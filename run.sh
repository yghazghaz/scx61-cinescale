#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

command=${1:-run}
if (($#)); then shift; fi

case "$command" in
  up) docker compose up -d --build --wait --wait-timeout 120 ;;
  checkpoint)
    docker compose up -d --build --wait --wait-timeout 120
    docker compose exec -T node0 python3 src/distributed/cluster_status.py
    docker compose exec -T node0 python3 src/serial/train.py "$@"
    ;;
  status) docker compose exec -T node0 python3 src/distributed/cluster_status.py "$@" ;;
  run) docker compose exec -T node0 python3 src/serial/train.py "$@" ;;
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
  *) printf 'Usage: bash run.sh [checkpoint|up|status|run|crossover|down]\n' >&2; exit 2 ;;
esac
