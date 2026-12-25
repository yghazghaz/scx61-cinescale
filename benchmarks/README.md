# Benchmarks

## Five-worker crossover

Prepare the ratings, start the cluster, and verify registrations from the repository root.

```sh
python data/download.py 100k
python data/download.py 1m
python data/download.py 2m
docker compose up -d --build --wait --wait-timeout 120
docker compose exec -T node0 python3 src/distributed/cluster_status.py
```

If port 18080 is already in use, set `CINESCALE_UI_PORT` to a free port before starting Compose. This only changes the host address for the master UI.

The `2m` download also prepares the full `10m` input. Run `bash run.sh crossover` for all four sizes or `bash run.sh crossover 2m` for just the two-million-row comparison. The script runs three fits in each mode and appends to `benchmarks/crossover_repro.csv`. Start with a fresh results path for each session if you want session-specific medians. Set `CINESCALE_RESULTS` to change the output path in the container.

From PowerShell, both modes for 2M can be reproduced with these commands. Substitute the dataset key and path from [the ratings table](../data/README.md) to run another size.

```powershell
docker compose exec -T node0 python3 -u benchmarks/run_benchmarks.py --dataset 2m --ratings data/raw/2m/ratings.dat --mode cluster --workers 5 --repeats 3 --results benchmarks/crossover_repro.csv
docker compose exec -T node0 python3 -u benchmarks/run_benchmarks.py --dataset 2m --ratings data/raw/2m/ratings.dat --mode local --local-cores 1 --repeats 3 --results benchmarks/crossover_repro.csv
python benchmarks/run_benchmarks.py --summarize --results benchmarks/crossover_repro.csv
python -m pip install matplotlib
python benchmarks/plot_results.py --results benchmarks/crossover_repro.csv --docs docs/reproduced-crossover
```

[`crossover_results.csv`](crossover_results.csv) records all 24 fits from the five-worker comparison. The historical `checkpoint_results.csv` and `cache_results.csv` record the earlier one- and two-worker experiments.

## Worker scaling on MovieLens 100K

Run `bash benchmarks/run_benchmarks.sh` for three fit measurements each at 1, 2, and 4 workers. The wrapper restores all five workers when it exits. The recorded comparison pools the runs committed in `checkpoint_results.csv` and reports the median, speedup relative to one worker, and efficiency. [Measured worker scaling](../docs/worker-scaling.md)

The [same-host comparison](../docs/same-host-worker-scaling.md) uses nine separate fits in [same-host-results.csv](same-host-results.csv). The control dashboard uses this series for worker scaling.

## results.csv, from run_benchmarks.py

One row per timed run.

| column | meaning |
| --- | --- |
| timestamp_utc | when the run started |
| dataset | sample, 100k, 1m, 2m, 10m, 25m |
| mode | local or cluster |
| workers | verified worker count in cluster mode, or the baseline label `1` in local mode |
| repeat | 1-based repetition inside the batch |
| fit_seconds | als.fit only |
| prepare_seconds | read, parse and materialize of the training rows |
| evaluate_seconds | prediction and RMSE |
| test_rmse, test_scored, train_ratings | quality and split facts |
| rank, iterations, reg, seed, user_blocks, item_blocks | model settings, identical across modes |
| master, executors | which cluster and which executors did the work |
| cores, ram_gb, host | the machine that produced the row |
| note | how the cluster was brought up, anything that explains the row |

Commands:

```text
python3 benchmarks/run_benchmarks.py --dataset 100k --ratings data/raw/100k/u.data --mode local --workers 1 --repeats 3
docker compose exec -T node0 python3 benchmarks/run_benchmarks.py --dataset 100k --ratings data/raw/100k/u.data --mode cluster --workers 5 --repeats 3
python3 benchmarks/run_benchmarks.py --summarize
python3 benchmarks/plot_results.py
```

`--summarize` prints the median per dataset, mode and worker count, the worker
speedup against the one-worker median for the same dataset, the local against
cluster comparison, and the smallest tested dataset where the cluster wins.

Cluster runs require exactly `--workers` active workers before starting. Each result also checks that the application reports the driver plus that many executor addresses.

## cache_results.csv, from cache_experiment.py

One row per phase, so the setup cost stays separate from the fits.

| column | meaning |
| --- | --- |
| cache_mode | cached or uncached |
| phase | setup (the persist and materialize) or fit |
| fit_index | 1..n on fit rows, empty on the setup row |
| seconds | wall time of that phase |
| partitions | partitions in the training DataFrame, must match between modes |
| the rest | dataset, mode, settings, master, machine |

```text
python3 benchmarks/cache_experiment.py --dataset 1m --ratings data/raw/1m/ratings.dat --fits 3
docker compose exec -T node0 python3 benchmarks/cache_experiment.py --dataset 1m --ratings data/raw/1m/ratings.dat --mode cluster --fits 3
```

The script runs one untimed warm-up fit first. Without it the first timed fit
carries class loading and JIT and the mode that runs second looks faster than it
is. `warmup_seconds` in the JSON shows what the warm-up cost.
