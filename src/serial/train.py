"""Train one-process explicit-feedback ALS-WR and score unseen movies."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from threadpoolctl import threadpool_limits


RATINGS_FORMATS = {"sample": ",", "100k": "\t", "1m": "::", "2m": "::", "10m": "::", "25m": ","}
SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample" / "ratings.csv"
RATING_DTYPE = np.dtype([("user", "i4"), ("movie", "i4"), ("rating", "f8")])


def load_ratings(path, dataset):
    delimiter = RATINGS_FORMATS[dataset]

    def records():
        with path.open(encoding="utf-8") as source:
            if dataset in ("sample", "25m"):
                next(source, None)
            for row in source:
                user, movie, rating, _ = row.split(delimiter)
                yield int(user), int(movie), float(rating)

    ratings = np.fromiter(records(), dtype=RATING_DTYPE)
    if len(ratings) < 2 or not np.isfinite(ratings["rating"]).all():
        raise ValueError("Expected at least two rows and finite ratings")
    return ratings


def test_mask(ratings, seed):
    # Integer arithmetic lets Spark reproduce the exact same split without relying on file order.
    users = ratings["user"].astype(np.int64)
    movies = ratings["movie"].astype(np.int64)
    buckets = (users * 73_856_093 + movies * 19_349_663 + seed * 83_492_791) % 1_000_003
    return buckets < 200_000


def group_ratings(target, neighbor, values, size):
    order = np.argsort(target, kind="stable")
    starts = np.concatenate(([0], np.cumsum(np.bincount(target, minlength=size))))
    return starts, neighbor[order], values[order]


def solve_factors(grouped, fixed, regularizer):
    starts, neighbors, values = grouped
    factors = np.empty((len(starts) - 1, fixed.shape[1]))
    for index, (start, stop) in enumerate(zip(starts[:-1], starts[1:])):
        design = fixed[neighbors[start:stop]]
        # ALS-WR scales the regularization for an entity by its number of ratings.
        lhs = design.T @ design + (stop - start) * regularizer
        rhs = design.T @ values[start:stop]
        factors[index] = np.linalg.solve(lhs, rhs)
    return factors


def fit(users, movies, values, n_users, n_movies, rank, iterations, reg, seed):
    by_user = group_ratings(users, movies, values, n_users)
    by_movie = group_ratings(movies, users, values, n_movies)
    regularizer = reg * np.eye(rank)
    movie_factors = np.random.default_rng(seed).normal(0, 0.1, (n_movies, rank))
    for _ in range(iterations):
        user_factors = solve_factors(by_user, movie_factors, regularizer)
        movie_factors = solve_factors(by_movie, user_factors, regularizer)
    return user_factors, movie_factors


def evaluate(test, user_ids, movie_ids, user_factors, movie_factors):
    users = np.searchsorted(user_ids, test["user"]).clip(max=len(user_ids) - 1)
    movies = np.searchsorted(movie_ids, test["movie"]).clip(max=len(movie_ids) - 1)
    known = (user_ids[users] == test["user"]) & (movie_ids[movies] == test["movie"])
    predictions = np.einsum("ij,ij->i", user_factors[users[known]], movie_factors[movies[known]])
    rmse = float(np.sqrt(np.mean((predictions - test["rating"][known]) ** 2))) if len(predictions) else None
    return rmse, len(predictions)


def recommend(user_index, seen, movie_ids, user_factors, movie_factors, top_k):
    candidates = ~np.isin(movie_ids, seen)
    movie_ids = movie_ids[candidates]
    scores = movie_factors[candidates] @ user_factors[user_index]
    best = np.argsort(-scores, kind="stable")[:top_k]
    return [{"movie_id": int(movie_ids[i]), "predicted_rating": round(float(scores[i]), 4)} for i in best]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=RATINGS_FORMATS, default="sample")
    parser.add_argument("--ratings", type=Path)
    parser.add_argument("--rank", type=int, default=10)
    parser.add_argument("--iterations", type=int, default=10)
    parser.add_argument("--reg", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--user", type=int, help="User ID to recommend for (default: first training user)")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    if args.dataset != "sample" and args.ratings is None:
        parser.error("--ratings is required for a MovieLens dataset")
    if min(args.rank, args.iterations, args.top_k) < 1 or args.seed < 0 or not np.isfinite(args.reg) or args.reg <= 0:
        parser.error("rank, iterations, top-k and reg must be positive and seed must be nonnegative")

    ratings = load_ratings(args.ratings or SAMPLE, args.dataset)
    held_out = test_mask(ratings, args.seed % 1_000_003)
    train, test = ratings[~held_out], ratings[held_out]
    if not len(train) or not len(test):
        parser.error("the split needs both training and test ratings")
    user_ids, users = np.unique(train["user"], return_inverse=True)
    movie_ids, movies = np.unique(train["movie"], return_inverse=True)
    user = args.user if args.user is not None else int(user_ids[0])
    user_index = int(np.searchsorted(user_ids, user))
    if user_index == len(user_ids) or user_ids[user_index] != user:
        parser.error(f"user {user} has no training ratings")

    with threadpool_limits(limits=1, user_api="blas"):
        started = perf_counter()
        user_factors, movie_factors = fit(
            users, movies, train["rating"], len(user_ids), len(movie_ids),
            args.rank, args.iterations, args.reg, args.seed,
        )
        fit_seconds = perf_counter() - started
        rmse, scored = evaluate(test, user_ids, movie_ids, user_factors, movie_factors)
        seen = ratings["movie"][ratings["user"] == user]
        recommendations = recommend(user_index, seen, movie_ids, user_factors, movie_factors, args.top_k)

    print(json.dumps({
        "implementation": "serial_numpy_als_wr",
        "dataset": args.dataset,
        "ratings": len(ratings),
        "train_ratings": len(train),
        "test_ratings": len(test),
        "test_scored": scored,
        "test_rmse": rmse,
        "rank": args.rank,
        "iterations": args.iterations,
        "reg": args.reg,
        "seed": args.seed,
        "fit_seconds": fit_seconds,
        "recommendations_for_user": user,
        "recommendations": recommendations,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
