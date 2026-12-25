"""Use the project’s MovieLens split and ALS-WR trainer for cinema discovery."""

import csv
import re
from pathlib import Path
from statistics import median
from zipfile import Path as ArchivePath, ZipFile

import numpy as np
from threadpoolctl import threadpool_limits

from ..serial.train import evaluate, fit, load_ratings, test_mask


ROOT = Path(__file__).resolve().parents[2]
RANK = 10
ITERATIONS = 10
REG = 0.1
SEED = 42
DEMO_USER = 2
MIN_SUPPORT = 45
DEFAULT_FEATURE = 89
ART = {1, 12, 50, 56, 64, 89, 100, 127, 181, 258, 272, 286, 288, 294, 318, 427, 483, 496, 657}
FEATURE_ART = "/art/blade-runner-wide.webp"
SYNOPSES = {
    89: "In a rain-soaked future Los Angeles, a retired detective is called back to hunt four fugitives who are almost human.",
    427: "In a small Southern town, a young girl watches her father defend a Black man in a trial that exposes the town’s deep prejudices.",
    318: "During the Holocaust, an opportunistic businessman risks his fortune and his life to protect the Jewish workers in his factory.",
    64: "Two men serving time in a Maine prison develop a friendship that helps them endure decades behind bars.",
    483: "An American nightclub owner in wartime Morocco must decide whether to help a former lover and her husband escape.",
    496: "On Christmas Eve, a man in despair is shown what his town would have become if he had never been born.",
    657: "A veteran plagued by recurring nightmares uncovers a conspiracy tied to his platoon’s captivity during the Korean War.",
    50: "A farm boy joins a rebel alliance and sets out to rescue a princess from a galactic empire.",
    100: "A Minnesota police chief investigates a series of murders after a car salesman’s kidnapping scheme goes wrong.",
    258: "A radio astronomer discovers a signal that could be humanity’s first message from an extraterrestrial civilization.",
    181: "The Rebel Alliance launches a final assault as Luke Skywalker confronts his father and the Emperor.",
    294: "A lawyer’s career and family life unravel when a birthday wish forces him to tell the truth for a day.",
    286: "At an abandoned Italian villa, a critically burned pilot reveals a love affair through fragments of his wartime memories.",
    1: "A cowboy doll fears losing his place as a child’s favorite toy when a confident new space ranger arrives.",
}


def movie_metadata(archive):
    with archive.open("ml-100k/u.genre") as file:
        genres = [line.split(b"|")[0].decode("ascii") for line in file if b"|" in line]
    with archive.open("ml-100k/u.item") as file:
        for row in file:
            movie_id, raw_title, date, _, _, *flags = row.decode("latin-1").rstrip().split("|")
            match = re.search(r"\s+\((\d{4})\)$", raw_title)
            title = raw_title[:match.start()] if match else raw_title
            title = re.sub(r"^(.+), (The|A|An)(?=\s*\(|$)", r"\2 \1", title)
            movie_id = int(movie_id)
            yield {
                "id": movie_id,
                "title": title,
                "year": int(match[1]) if match else int(date[-4:]) if date else None,
                "genres": [name for name, flag in zip(genres, flags) if flag == "1" and name != "unknown"],
                "art": f"/art/{movie_id}.webp" if movie_id in ART else None,
                "synopsis": SYNOPSES.get(movie_id),
            }


class CinemaModel:
    def __init__(self, archive_path):
        with ZipFile(archive_path) as archive:
            ratings = load_ratings(ArchivePath(archive, "ml-100k/u.data"), "100k")
            self.movies = {movie["id"]: movie for movie in movie_metadata(archive)}
        self.genres = sorted({genre for movie in self.movies.values() for genre in movie["genres"]})
        counts = np.bincount(ratings["movie"])
        sums = np.bincount(ratings["movie"], weights=ratings["rating"])
        global_mean = ratings["rating"].mean()
        for movie_id, movie in self.movies.items():
            count = int(counts[movie_id])
            movie.update(votes=count, average=round(float(sums[movie_id]) / count, 2) if count else None)
        self.popular = sorted(self.movies, key=lambda item: (-self.movies[item]["votes"], item))
        self.community = sorted(self.movies, key=lambda item: (
            -(sums[item] + 30 * global_mean) / (counts[item] + 30), item,
        ))

        held_out = test_mask(ratings, SEED)
        train, test = ratings[~held_out], ratings[held_out]
        user_ids, users = np.unique(train["user"], return_inverse=True)
        self.movie_ids, movies = np.unique(train["movie"], return_inverse=True)
        self.factor_index = {int(movie): index for index, movie in enumerate(self.movie_ids)}
        self.support = counts[self.movie_ids] >= MIN_SUPPORT
        with threadpool_limits(limits=1, user_api="blas"):
            user_factors, self.factors = fit(
                users, movies, train["rating"], len(user_ids), len(self.movie_ids), RANK, ITERATIONS, REG, SEED,
            )
            rmse, scored = evaluate(test, user_ids, self.movie_ids, user_factors, self.factors)
        self.demo_factor = user_factors[np.searchsorted(user_ids, DEMO_USER)]
        self.demo_seen = set(int(movie) for movie in ratings["movie"][ratings["user"] == DEMO_USER])
        self.info = {
            "name": "NumPy ALS-WR", "dataset": "MovieLens 100K", "ratings": len(ratings),
            "users": len(np.unique(ratings["user"])), "items": len(self.movies), "rmse": rmse,
            "scored": scored, "rank": RANK, "iterations": ITERATIONS, "regularization": REG,
            "seed": SEED, "minimum_votes": MIN_SUPPORT,
        }

    def recommend(self, visitor_ratings, hidden, profile, limit=24):
        rated = {int(movie): score for movie, score in visitor_ratings.items()}
        known = {movie: score for movie, score in rated.items() if movie in self.factor_index}
        excluded = hidden | set(rated)
        if profile == "demo":
            factor = self.demo_factor
            excluded |= self.demo_seen
            source = "demo"
        elif not known:
            return [self.movies[movie] for movie in self.community if movie not in excluded][:limit], "community"
        else:
            # Fold in a new user using the existing movie factors and the ALS-WR user update.
            design = self.factors[[self.factor_index[movie] for movie in known]]
            factor = np.linalg.solve(design.T @ design + len(known) * REG * np.eye(RANK),
                                     design.T @ np.fromiter(known.values(), dtype=float))
            source = "personal"
        scores = np.einsum("ij,j->i", self.factors, factor)
        picks = []
        for index in np.argsort(-scores, kind="stable"):
            movie = int(self.movie_ids[index])
            if self.support[index] and movie not in excluded:
                picks.append({**self.movies[movie], "prediction": round(float(scores[index]), 2)})
                if len(picks) == limit:
                    break
        return picks, source


def benchmark_report():
    def read(name):
        with (ROOT / "benchmarks" / name).open(newline="", encoding="utf-8") as file:
            return list(csv.DictReader(file))

    trials = read("worker_comparison_2m.csv")
    locality = read("locality_experiment.csv")
    verification = read("same-host-results.csv")
    datasets = []
    for workers in (3, 5):
        modes = {}
        for mode, count in (("local", 1), ("cluster", workers)):
            rows = [row for row in trials if row["mode"] == mode and int(row["workers"]) == count]
            modes[mode] = {
                "seconds": median(float(row["fit_seconds"]) for row in rows),
                "rmse": median(float(row["test_rmse"]) for row in rows),
                "scored": int(rows[0]["test_scored"]), "runs": len(rows),
            }
        datasets.append({"key": f"{workers}w", "workers": workers, "ratings": 2_000_000, **modes})
    return {
        "datasets": datasets, "trials": len(trials),
        "verification": {"rmse": median(float(row["test_rmse"]) for row in verification)},
        "locality": [
            {"label": label, "seconds": median(float(row["fit_seconds"]) for row in locality
                                               if row["mode"] == mode and row["locality_wait"] == wait)}
            for mode, wait, label in (("local", "default", "Spark local"),
                                      ("cluster", "default", "Five workers"),
                                      ("cluster", "0s", "Five workers · 0s wait"))
        ],
    }
