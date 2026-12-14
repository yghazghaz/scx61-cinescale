# CineScale: Spark ALS entry point

`src/distributed/train_spark.py` is one program that trains the same ALS model in
two Spark modes, and prints one JSON result. `tests/test_correctness.py` compares
that result against the NumPy baseline, and `benchmarks/run_benchmarks.py` turns
it into a row of `benchmarks/results.csv`. Both read the program's stdout, so the
field names below are a contract, not a preference.

## The three things to be able to explain

### 1. What changes between `--mode local` and `--mode standalone`

Only the Spark session. The code path, the split, the model settings, the
evaluation and the recommendation rule are identical, which is the whole point:
the difference between the two runs should be distribution, not tuning.

| | `--mode local` | `--mode standalone` |
| --- | --- | --- |
| Master | `local[N]`, N from `--local-cores`, default 1 | `spark://node0:7077` |
| Where it runs | one JVM on the machine that started it | driver in `node0`, executors on `node1` through `node5` |
| Executor sizing | not applicable | `--executor-cores 1`, `--executor-memory 1g`, optional `spark.cores.max` |
| Evidence in the output | `master` is `local[1]`, `executors` has one address | `master` is `spark://node0:7077`, `executors` lists one driver address and five executor addresses |

`--mode cluster` is the same mode as `--mode standalone`. The team's tools pass
`cluster`; `standalone` is accepted because the checkpoint guide uses that word.
The JSON always reports `"mode": "cluster"` and records what was typed in
`mode_flag`, so a row in the CSV means the same thing whichever spelling produced it.

The benchmark runner verifies worker registrations before each cluster trial and checks that Spark reports the expected number of executor addresses afterward.

### 2. Where fit time is measured, and exactly what it covers

`fit_seconds` is wall clock around `als.fit(train_frame)` and nothing else.

It **includes** every ALS iteration, the factor solves and the shuffle work they
cause, which is exactly the work a cluster is supposed to make faster.

It **excludes**:

- Spark session startup and the JVM warm-up,
- reading and parsing the ratings file, and the bucket split,
- counting and caching the training rows (`prepare_seconds`),
- prediction, RMSE and the recommendation ranking (`evaluate_seconds`).

The split matters because reading a file measures disk and parse speed, which do
not change with the number of workers. One exception is deliberate: with
`--no-persist-input` the training rows are not cached, so the first `als.fit` has
to pull them in and that read lands inside `fit_seconds`. The default is to
persist, and the output records which one happened in `persist_input`.

### 3. Where RMSE is computed, and what it is computed against

After the fit: `model.transform(test)`, then a `RegressionEvaluator` with
`metricName="rmse"`, `labelCol="rating"`, `predictionCol="prediction"`.

It is computed against the **held-out pairs** of the shared split, pairs the model
never trained on. Two details decide whether the number is comparable:

- `coldStartStrategy="drop"` removes pairs whose user or movie never appears in
  training, because a model cannot score them. `test_scored` reports how many
  pairs survived, and `src/serial/train.py` applies the same rule, so the two
  counts must be equal. A difference there is a split bug, not a modelling
  difference, and `tests/test_correctness.py` fails on it.
- The tolerance is **0.02 absolute RMSE** at the same seed, checked on RMSE only.
  The reasoning is written in `tests/test_correctness.py`: the measured gap
  between the two implementations on 100K is 0.0064, and Spark's own RMSE moves by
  0.0119 across seeds, so anything tighter would fail for reasons unrelated to
  the implementation.

## Commands

Local mode, from the repository root. Needs PySpark 3.5.6 and a JVM on the host:

```text
python3 -m pip install pyspark==3.5.6
python3 src/distributed/train_spark.py --mode local
python3 src/distributed/train_spark.py --mode local --dataset 100k --ratings data/raw/100k/u.data
```

Standalone cluster, from the repository root with the Compose cluster already up:

```text
docker compose up -d --build --wait --wait-timeout 120
docker compose exec -T node0 python3 src/distributed/train_spark.py --mode standalone
docker compose exec -T node0 python3 src/distributed/train_spark.py --mode standalone --dataset 100k --ratings data/raw/100k/u.data
```

Keep a run so the benchmark or the correctness test can read it later:

```text
docker compose exec -T node0 python3 src/distributed/train_spark.py --mode standalone \
    --dataset 100k --ratings data/raw/100k/u.data \
    --output benchmarks/raw/spark_cluster_100k_s42.json
```

`--output` writes the same JSON that is printed, and creates the directory.

## The split both programs share

Both implementations hold out the same pairs using integer arithmetic on the
user id, the movie id and the seed, so file order and partitioning cannot change
the split:

```text
bucket = (user * 73_856_093 + movie * 19_349_663 + (seed % 1_000_003) * 83_492_791) % 1_000_003
held_out = bucket < 200_000
```

The constants live in `src/distributed/train_spark.py` and in `test_mask` in
`src/serial/train.py`. Change one, change the other, or the two programs stop
holding out the same pairs and every comparison after that is meaningless.

## Settings that must stay fixed between modes

`--rank 10 --iterations 10 --reg 0.1 --seed 42 --user-blocks 10 --item-blocks 10`
are the defaults and match `src/serial/train.py`. `--local-cores` defaults to 1,
like the serial baseline's single BLAS thread; raise it only when the recorded
comparison includes the core count, because a four-core local run and a one-core
local run answer different questions.

Spark's explicit-feedback ALS scales the regularisation of each user and movie by
its number of ratings, which is the ALS-WR objective the NumPy baseline
implements. That is why `reg 0.1` is comparable across the two and why the RMSEs
land within the tolerance instead of drifting apart.

## Output contract

The JSON carries, in the order the other tools use it:

- identity: `implementation`, `mode`, `mode_flag`, `master`, `executors`, `dataset`
- data: `ratings`, `train_ratings`, `test_ratings`, `test_scored`
- quality: `test_rmse`
- settings: `rank`, `iterations`, `reg`, `seed`, `user_blocks`, `item_blocks`, `persist_input`
- timing: `fit_seconds`, `prepare_seconds`, `evaluate_seconds`
- demo: `recommendations_for_user`, `recommendations` (movie id and predicted rating, best first, every movie that user rated already excluded)

`tests/test_correctness.py` reads `dataset`, `seed`, `ratings`, `train_ratings`,
`test_ratings`, `test_scored` and `test_rmse`. `benchmarks/run_benchmarks.py`
reads the timing fields plus the settings and the executors, and writes them into
the CSV columns of the same name.

## What this file does not do

It does not write the results CSV (the benchmark runner owns that), it does not
tune hyper-parameters, and it does not handle implicit feedback. It trains,
scores and prints, so the same run can be used for the correctness check and for
the timing without being run twice for two different purposes.
