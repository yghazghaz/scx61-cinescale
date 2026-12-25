#!/usr/bin/env python3
"""Train Spark MLlib ALS on CineScale ratings in local or standalone cluster mode.

One entry point, two Spark modes, the same maths in both:

    # one machine, one core, the way the serial baseline runs
    python3 src/distributed/train_spark.py --mode local

    # the standalone Compose cluster, run from node0 so the driver can reach node0:7077
    docker compose exec -T node0 python3 src/distributed/train_spark.py --mode standalone

`--mode standalone` and `--mode cluster` are the same mode. The team's other
tools pass `cluster` (benchmarks/run_benchmarks.py and tests/test_correctness.py
both do), and `standalone` is accepted so the checkpoint guide's wording works
too. The JSON output always reports the normalised value `cluster` in `mode`, and
what was typed in `mode_flag`.

The held-out split, the model settings and the recommendation rule match
src/serial/train.py, so the two programs can be compared pair by pair. The
program prints JSON with the serial baseline's field names plus the mode, the
Spark master and the executors that did the work.
"""

import argparse
import json
from pathlib import Path
from time import perf_counter

from pyspark import StorageLevel
from pyspark.ml.evaluation import RegressionEvaluator
from pyspark.ml.recommendation import ALS
from pyspark.sql import SparkSession
from pyspark.sql import functions as F


# Column delimiter of each official release, matching src/serial/train.py.
DELIMITERS = {"sample": ",", "100k": "\t", "1m": "::", "2m": "::", "10m": "::", "25m": ","}
SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample" / "ratings.csv"

# The shared split. These five numbers are the contract with src/serial/train.py
# (test_mask): change one here and the two programs stop holding out the same
# pairs. Integer arithmetic only, so file order never matters.
SPLIT_MODULUS = 1_000_003
SPLIT_CUTOFF = 200_000
USER_FACTOR = 73_856_093
MOVIE_FACTOR = 19_349_663
SEED_FACTOR = 83_492_791

# Defaults that must stay fixed between modes and against the serial baseline.
RANK = 10
ITERATIONS = 10
REG = 0.1
SEED = 42
USER_BLOCKS = 10
ITEM_BLOCKS = 10


def load_ratings(spark, path, dataset):
    """Read a ratings file with the same column order and delimiter as the serial loader."""
    parts = F.split(F.col("value"), DELIMITERS[dataset])
    rows = spark.read.text(str(path)).select(
        parts.getItem(0).cast("long").alias("user"),
        parts.getItem(1).cast("long").alias("movie"),
        parts.getItem(2).cast("double").alias("rating"),
    )
    # A header line casts to null on all three columns and is dropped here, the
    # way the serial loader skips the first line of the sample.
    ratings = rows.filter(
        F.col("user").isNotNull() & F.col("movie").isNotNull() & F.col("rating").isNotNull()
    )
    if ratings.filter(F.isnan("rating")).limit(1).count():
        raise SystemExit("Found a non-finite rating in the input")
    return ratings


def mark_held_out(ratings, seed):
    """Tag the held-out pairs with the same bucket formula the serial baseline uses."""
    bucket = (
        F.col("user") * USER_FACTOR
        + F.col("movie") * MOVIE_FACTOR
        + (seed % SPLIT_MODULUS) * SEED_FACTOR
    ) % SPLIT_MODULUS
    return ratings.withColumn("is_test", bucket < SPLIT_CUTOFF)


def build_session(args, mode):
    """Build the Spark session for the requested mode.

    Local mode pins the driver to `local[N]` cores. Standalone mode points the
    driver at the cluster master and sizes the executors.
    """
    builder = SparkSession.builder.appName("CineScale ALS " + args.dataset + " " + mode)
    if mode == "local":
        builder = builder.master(args.master or "local[" + str(args.local_cores) + "]")
    else:
        builder = builder.master(args.master or args.cluster_master)
        builder = builder.config("spark.executor.cores", str(args.executor_cores))
        builder = builder.config("spark.executor.memory", args.executor_memory)
        if args.zero_locality_wait:
            builder = builder.config("spark.locality.wait", "0s")
        if args.total_executor_cores:
            builder = builder.config("spark.cores.max", str(args.total_executor_cores))
    if args.driver_host:
        builder = builder.config("spark.driver.host", args.driver_host)
    return builder.getOrCreate()


def executors_seen(spark):
    """Addresses of the executors the application actually used, sorted.

    In cluster mode this is the evidence that the work reached both workers: an
    empty or single-entry list means the cluster was not doing the training.
    """
    seen = []
    try:
        status = spark.sparkContext._jsc.sc().getExecutorMemoryStatus()
        keys = status.keySet().iterator()
        while keys.hasNext():
            seen.append(str(keys.next()))
    except Exception:
        return []
    return sorted(seen)


def top_recommendations(model, train, ratings, user, top_k):
    """Score unseen movies for one user.

    Every movie the user rated is excluded, including the ones held out for
    testing, which is the rule src/serial/train.py follows.
    """
    rated = ratings.filter(F.col("user") == user).select("movie")
    candidates = (
        train.select("movie")
        .distinct()
        .join(rated, "movie", "left_anti")
        .withColumn("user", F.lit(user))
    )
    rows = (
        model.transform(candidates)
        .orderBy(F.desc("prediction"), F.asc("movie"))
        .limit(top_k)
        .collect()
    )
    return [
        {"movie_id": int(row["movie"]), "predicted_rating": round(float(row["prediction"]), 4)}
        for row in rows
    ]


def parse_args():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--mode", choices=("local", "cluster", "standalone"), default="local",
                        help="local (one machine) or standalone/cluster (the Compose cluster)")
    parser.add_argument("--master", help="Explicit Spark master URL; overrides the mode default")
    parser.add_argument("--cluster-master", default="spark://node0:7077")
    parser.add_argument("--local-cores", type=int, default=1,
                        help="Cores for local mode (default 1, like the serial baseline)")
    parser.add_argument("--executor-cores", type=int, default=1)
    parser.add_argument("--executor-memory", default="1g")
    parser.add_argument("--total-executor-cores", type=int, help="spark.cores.max in cluster mode")
    parser.add_argument("--zero-locality-wait", action="store_true",
                        help="Cluster only: schedule tasks immediately without waiting for preferred locality")
    parser.add_argument("--driver-host",
                        help="spark.driver.host, needed when the driver runs outside the cluster network")
    parser.add_argument("--dataset", choices=DELIMITERS, default="sample")
    parser.add_argument("--ratings", type=Path)
    parser.add_argument("--rank", type=int, default=RANK)
    parser.add_argument("--iterations", type=int, default=ITERATIONS)
    parser.add_argument("--reg", type=float, default=REG)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--user-blocks", type=int, default=USER_BLOCKS)
    parser.add_argument("--item-blocks", type=int, default=ITEM_BLOCKS)
    parser.add_argument("--user", type=int, help="User ID to recommend for (default: the first training user)")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--no-persist-input", dest="persist_input", action="store_false",
                        help="Do not cache the training rows, so fit time includes reading them")
    parser.add_argument("--output", type=Path, help="Also write the JSON result to this path")
    args = parser.parse_args()
    if args.zero_locality_wait and args.mode == "local":
        parser.error("--zero-locality-wait requires cluster or standalone mode")

    if args.dataset != "sample" and args.ratings is None:
        parser.error("--ratings is required for a MovieLens dataset")
    if min(args.rank, args.iterations, args.top_k, args.user_blocks, args.item_blocks) < 1:
        parser.error("rank, iterations, top-k and the block counts must be positive")
    if args.seed < 0:
        parser.error("seed must be nonnegative")
    if not args.reg > 0:
        parser.error("reg must be positive")
    return args


def main():
    args = parse_args()
    mode = "local" if args.mode == "local" else "cluster"
    path = args.ratings or SAMPLE

    spark = build_session(args, mode)
    spark.sparkContext.setLogLevel("WARN")

    ratings = mark_held_out(load_ratings(spark, path, args.dataset), args.seed).persist(
        StorageLevel.MEMORY_AND_DISK
    )
    train = ratings.filter(~F.col("is_test")).drop("is_test")
    test = ratings.filter(F.col("is_test")).drop("is_test")

    # Everything that is not model fitting is timed separately, so fit_seconds
    # covers als.fit and nothing else.
    prepare_started = perf_counter()
    total_ratings = ratings.count()
    train_frame = train.persist(StorageLevel.MEMORY_AND_DISK) if args.persist_input else train
    train_ratings = train_frame.count()
    test_ratings = test.count()
    prepare_seconds = perf_counter() - prepare_started
    if not train_ratings or not test_ratings:
        raise SystemExit("The split needs both training and held-out ratings")

    user = args.user
    if user is None:
        user = train_frame.agg(F.min("user")).first()[0]
    if not train_frame.filter(F.col("user") == user).limit(1).count():
        raise SystemExit("user " + str(user) + " has no training ratings")

    als = ALS(
        rank=args.rank,
        maxIter=args.iterations,
        regParam=args.reg,
        seed=args.seed,
        userCol="user",
        itemCol="movie",
        ratingCol="rating",
        implicitPrefs=False,
        nonnegative=False,
        coldStartStrategy="drop",
        numUserBlocks=args.user_blocks,
        numItemBlocks=args.item_blocks,
    )

    fit_started = perf_counter()
    model = als.fit(train_frame)
    fit_seconds = perf_counter() - fit_started

    evaluate_started = perf_counter()
    predictions = model.transform(test)
    rmse = RegressionEvaluator(
        metricName="rmse", labelCol="rating", predictionCol="prediction"
    ).evaluate(predictions)
    scored = predictions.count()
    recommendations = top_recommendations(model, train_frame, ratings, user, args.top_k)
    evaluate_seconds = perf_counter() - evaluate_started

    result = {
        "implementation": "spark_ml_als",
        "mode": mode,
        "mode_flag": args.mode,
        "master": spark.sparkContext.master,
        "locality_wait": spark.sparkContext.getConf().get("spark.locality.wait", "3s"),
        "executors": executors_seen(spark),
        "dataset": args.dataset,
        "ratings": total_ratings,
        "train_ratings": train_ratings,
        "test_ratings": test_ratings,
        "test_scored": scored,
        "test_rmse": rmse,
        "rank": args.rank,
        "iterations": args.iterations,
        "reg": args.reg,
        "seed": args.seed,
        "user_blocks": args.user_blocks,
        "item_blocks": args.item_blocks,
        "persist_input": args.persist_input,
        "fit_seconds": fit_seconds,
        "prepare_seconds": prepare_seconds,
        "evaluate_seconds": evaluate_seconds,
        "recommendations_for_user": int(user),
        "recommendations": recommendations,
    }
    text = json.dumps(result, indent=2, allow_nan=False)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    spark.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
