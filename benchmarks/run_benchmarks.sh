#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

results=${CINESCALE_RESULTS:-benchmarks/worker_scaling_repro.csv}
workers=(node1 node2 node3 node4 node5)
"${PYTHON:-$(command -v python || command -v python3)}" data/download.py 100k
bash run.sh up

restore_workers() {
  docker compose up -d --no-build --wait --wait-timeout 120
}
trap restore_workers EXIT

for count in 1 2 4; do
  docker compose stop "${workers[@]:count}"
  docker compose up -d --no-build --wait --wait-timeout 120 node0 "${workers[@]:0:count}"
  ready=false
  for ((attempt=1; attempt<=18; attempt++)); do
    if docker compose exec -T node0 python3 src/distributed/cluster_status.py --expect-workers "$count"; then
      ready=true
      break
    fi
    sleep 5
  done
  if [[ "$ready" != true ]]; then
    printf 'Spark did not report %s workers in time.\n' "$count" >&2
    exit 1
  fi
  docker compose exec -T node0 python3 -u benchmarks/run_benchmarks.py \
    --dataset 100k --ratings data/raw/100k/u.data --mode cluster --workers "$count" \
    --repeats 3 --results "$results"
done

docker compose exec -T node0 python3 benchmarks/run_benchmarks.py --summarize --results "$results"
