# Checkpoint

The Week 1 course cluster uses a Docker bridge named `clusternet` and three nodes named `node0`, `node1`, and `node2`. CineScale keeps those roles and runs Spark's master and worker processes directly in the containers. Each worker is healthy once the master lists it as `ALIVE`.

## Verified on 8 December 2026

`docker compose up -d --build --wait --wait-timeout 120` completed with all three services healthy. The status command returned `Spark master ALIVE. Registered workers: node1, node2`. The web UI is published on host port 18080 because this machine already had a listener on 8080. `CINESCALE_UI_PORT` can override the host port.

The bundled SparkPi example completed with one executor on `node1` and one on `node2` and printed `Pi is roughly 3.1364189205236506`.

```sh
docker compose exec -T node0 bash -c 'exec /opt/spark/bin/spark-submit --master spark://node0:7077 --conf spark.driver.host=node0 --total-executor-cores 2 --executor-cores 1 --executor-memory 512m --class org.apache.spark.examples.SparkPi /opt/spark/examples/jars/spark-examples_*.jar 8'
```

These are individual serial runs inside `node0` with the pinned dependencies.

| Dataset | Training ratings | Scored / held out | Fit time (s) | Test RMSE |
| --- | ---: | ---: | ---: | ---: |
| Offline sample | 421 | 107 / 107 | 0.0334 | 1.2169 |
| MovieLens 100K | 80,006 | 19,964 / 19,994 | 0.4916 | 0.9202 |

The MovieLens archive was checked against the [TensorFlow Datasets SHA-256](https://github.com/tensorflow/datasets/blob/master/tensorflow_datasets/url_checksums/movielens.txt) before extraction because the download host's TLS certificate did not validate on this machine. The downloader uses standard HTTPS certificate verification.

## Build notes

If the Docker build cannot access PyPI but the host can, download the pinned wheels to `.wheelhouse/` before running `docker compose up`. The build uses that directory when it is present. For Linux x86-64 containers with Python 3.10, run the following on the host.

```text
python -m pip download --platform manylinux2014_x86_64 --python-version 3.10 --only-binary=:all: --dest .wheelhouse -r requirements.txt
```

## What the serial baseline measures

The plain Python baseline uses NumPy with BLAS limited to one thread. It uses explicit ratings, rank 10, 10 iterations, regularization 0.1, and seed 42. The two alternating steps use the ALS-WR objective, which scales the regularization for each user or movie by the number of its training ratings. The `fit_seconds` timer includes grouping training rows for ALS and all factor updates. It excludes loading, the train-test split, ID encoding, evaluation, and recommendation ranking.

The split uses a deterministic bucket calculated from user ID, movie ID, and seed. Reuse the formula in `test_mask` when building the PySpark version so both implementations hold out the same pairs. Report the scored count alongside RMSE because IDs absent from training cannot be scored. For later correctness checks, establish a tolerance for prediction quality on the same held-out pairs. Spark and NumPy initialize and solve in different orders, and learned factor coordinates need not agree element by element. The demo excludes all movies the chosen user already rated, including their held-out ratings.

## Plan for the crossover benchmark

- Compare the same Spark code and settings in local and standalone modes. Record the local core limit, worker count, executor cores and memory, and host hardware.
- Measure ALS fit after input preparation with rank, iterations, regularization, seed, and ALS block settings fixed. For the course's worker-scaling analysis, run 1, 2, and 4 workers three times per setting and report medians. Use the one-worker Spark median for the worker-scaling speedup denominator.
- Report the smallest tested dataset at which the cluster median beats the local median. If the winning mode changes between two dataset sizes, the measurements bracket the crossover. If the cluster never wins, report that outcome for the tested sizes. A faster cluster run establishes a timing crossover. Claim a single-machine capacity limit only if supported by a failure or a defined training-time target.
