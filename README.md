# CineScale

CineScale measures how MovieLens ALS training time changes with data size and asks when a Spark cluster first beats Spark on one machine.

## Team

SCx61 Distributed Computing, BFCAI Benha University, Fall 2026. [Team and contributions](CONTRIBUTIONS.md)

## Demo

[Watch the 3:36 narrated demo](docs/demo.mp4) · [Demo commands](docs/demo.md) · [Presentation PDF](docs/slides.pdf)

![Spark master UI with five active workers and completed CineScale runs](docs/screenshots/spark-master.png)

## The problem

A recommendation service learns user preferences from sparse ratings and uses them to rank unseen movies. CineScale times the same Spark MLlib ALS workload in local and cluster modes on MovieLens 100K, 1M, and 10M. A reproducible 2M subset adds a measurement between 1M and 10M.

## Architecture

One Docker bridge connects the Spark standalone master on `node0` to five workers on `node1` through `node5`. Each worker supplies one core and 1 GiB of executor heap. The [Week 1 checkpoint](docs/checkpoint.md) used two workers and includes the one-process NumPy correctness baseline.

ALS holds the movie factors fixed while updating the user factors, then holds the user factors fixed while updating the movie factors. All user solves within the first half-step are independent. The same is true of the movie solves within the second half-step. Spark distributes these solves in blocks. The serial program performs the solves sequentially. [Spark MLlib ALS guide](https://spark.apache.org/docs/3.5.6/ml-collaborative-filtering.html)

![CineScale architecture](docs/architecture.png)

## Quick start

Start Docker Desktop or Docker Engine, then run these commands from the repo root. The first build downloads the pinned Spark image and Python dependencies. Subsequent runs can use the bundled sample offline.

```sh
git clone https://github.com/yghazghaz/scx61-cinescale.git
cd scx61-cinescale
bash run.sh demo
```

The demo starts the cluster, confirms all five registrations, and runs both the serial and Spark models on the bundled sample. Use the MovieLens 100K check below to compare correctness. If Docker cannot download the build dependencies, the Bash script retries with pinned wheels downloaded by host Python. [Manual build fallback](docs/checkpoint.md#build-notes)

```text
docker compose up -d --build --wait --wait-timeout 120
docker compose ps
docker compose exec -T node0 python3 src/distributed/cluster_status.py
docker compose exec -T node0 python3 src/serial/train.py
docker compose exec -T node0 python3 src/distributed/train_spark.py --mode cluster
```

Open the [Spark master UI](http://localhost:18080) to see all five workers. The serial command prints fit time, held-out RMSE, scored test count, and five recommended movie IDs. Bash users can run the same steps with `bash run.sh up`, `bash run.sh status`, and `bash run.sh`. To run on MovieLens 100K, use the commands below. On Bash, `bash data/download.sh 100k` also downloads the data.

```text
python data/download.py 100k
docker compose exec -T node0 python3 src/serial/train.py --dataset 100k --ratings data/raw/100k/u.data
docker compose down
```

To run only the serial demo on the host, use Python 3.10–3.13 with `python -m pip install -r requirements.txt` and `python src/serial/train.py`.

## Results

| Ratings | Spark local median (s) | Five-worker median (s) |
| ---: | ---: | ---: |
| 100,000 | 7.1751 | 11.2761 |
| 1,000,209 | 9.8154 | 13.6184 |
| 2,000,000 | 17.0575 | 24.0543 |
| 10,000,054 | 33.2118 | 45.3885 |

[Full comparison](docs/crossover.md) · [Worker speedup and efficiency](docs/worker-scaling.md) · [Earlier measurements and the cache experiment](docs/earlier-results.md)

Run `bash run.sh bench` for the MovieLens 100K worker-scaling benchmark.

## Correctness

The serial and Spark programs use the same pair-based holdout split. On 100K both scored 19,964 ratings. Spark RMSE was 0.913757 and NumPy RMSE was 0.920158, a difference of 0.006400 within the 0.02 tolerance. [Final PASS evidence](docs/final-verification.md)

```sh
python data/download.py 100k
bash run.sh test --dataset 100k --ratings data/raw/100k/u.data
```

## What broke and how we fixed it

The first Compose setup sent three builds to the same image tag at once. We moved the build to `node0` and reused its image for both workers. [Failure log](docs/FAILURE_LOG.md)

## Limitations and next steps

Use the NumPy baseline as the correctness reference. The crossover experiment compares two configurations of the same Spark MLlib job.

## Tech stack

Apache Spark and PySpark 3.5.6, Java 17, Python 3.10 in Docker, Docker Compose v2, NumPy 2.2.6, and threadpoolctl 3.6.0. See [dataset details](data/README.md) for formats and licenses.

## Acknowledgements

SCx61 course staff and the Week 1 cluster lab, BFCAI Benha University. MovieLens ratings are provided by [GroupLens Research](https://grouplens.org/datasets/movielens/).

- Zhou et al. (2008), [Large-Scale Parallel Collaborative Filtering for the Netflix Prize](https://doi.org/10.1007/978-3-540-68880-8_32).
- Harper and Konstan (2015), [The MovieLens Datasets: History and Context](https://doi.org/10.1145/2827872).
## Our extension

**Problem it solves.** Find the smallest tested ratings dataset where distributing ALS training reduces fit time.

**Course concept used.** Week 7 Spark and scaling. With movie factors fixed, ALS solves user blocks in parallel. With user factors fixed, it solves movie blocks in parallel. Spark sends tasks and exchanges factor blocks across executors.

**What we built.** Run the same Spark trainer in local mode and on five standalone workers. Use the official MovieLens 100K, 1M, and 10M releases plus a deterministic 2M subset of MovieLens 10M.

**Baseline.** Spark `local[1]` in `node0`. Both modes read the same ratings file, use the same held-out split and ALS settings, and time three fits per configuration. The benchmark checks all five worker registrations and the executor count for every cluster result.

**Result.** Spark local had the lower median fit time at all four tested sizes. At 2M ratings, Spark local took **17.06 s** and five workers took **24.05 s**. At the full 10M, Spark local took **33.21 s** and five workers took **45.39 s**.

**Proof.** Run `bash run.sh crossover 2m 100k 1m 10m` after preparing the inputs. [Results and chart](docs/crossover.md) · [PowerShell commands](benchmarks/README.md#five-worker-crossover)

**Limits.** All containers share one physical host. The two configurations offer different core budgets, so the comparison measures fit time for those configurations. A capacity claim needs a defined time target or a failed run.
