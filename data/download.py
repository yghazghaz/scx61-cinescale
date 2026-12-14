"""Download MovieLens ratings from GroupLens without adding them to Git."""

import argparse
import hashlib
import shutil
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile


DATASETS = {
    "100k": ("ml-100k", "ml-100k/u.data"),
    "1m": ("ml-1m", "ml-1m/ratings.dat"),
    "10m": ("ml-10m", "ml-10M100K/ratings.dat"),
    "25m": ("ml-25m", "ml-25m/ratings.csv"),
}
ARCHIVE_HASHES = {
    "100k": ("sha256", "50d2a982c66986937beb9ffb3aa76efe955bf3d5c6b761f4e3a7cd717c6a3229"),
    "1m": ("sha256", "a6898adb50b9ca05aa231689da44c217cb524e7ebd39d264c56e2832f2c54e20"),
    "10m": ("md5", "ce571fd55effeba0271552578f2648bd"),
    "25m": ("sha256", "8b21cfb7eb1706b4ec0aac894368d90acf26ebdfb6aced3ebd4ad5bd1eb9c6aa"),
}
SUBSET_ROWS = 2_000_000


def verify_archive(archive, dataset):
    algorithm, expected = ARCHIVE_HASHES[dataset]
    digest = hashlib.new(algorithm, usedforsecurity=False)
    with archive.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"{archive.name}: MovieLens {dataset} {algorithm} checksum mismatch")


def extract_ratings(dataset, destination, archive_path):
    archive_name, member = DATASETS[dataset]
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as scratch:
        ratings = Path(scratch) / destination.name
        if archive_path is None:
            archive_path = Path(scratch) / f"{archive_name}.zip"
            url = f"https://files.grouplens.org/datasets/movielens/{archive_name}.zip"
            with urlopen(url, timeout=60) as source, archive_path.open("wb") as target:
                shutil.copyfileobj(source, target)
        verify_archive(archive_path, dataset)
        with ZipFile(archive_path) as archive, archive.open(member) as source, ratings.open("wb") as target:
            shutil.copyfileobj(source, target)
        ratings.replace(destination)


def write_subset(full_ratings, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as scratch:
        subset = Path(scratch) / destination.name
        with full_ratings.open("rb") as source, subset.open("wb") as target:
            # Select rows 5, 10, ... through 10,000,000 to cover the full release.
            count = 0
            for row in islice(source, 4, SUBSET_ROWS * 5, 5):
                target.write(row)
                count += 1
        if count != SUBSET_ROWS:
            raise ValueError(f"Expected {SUBSET_ROWS:,} subset rows, found {count:,}")
        subset.replace(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", choices=(*DATASETS, "2m"), nargs="?", default="100k")
    parser.add_argument("--archive", type=Path, help="Use a local official ZIP and verify its checksum")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    raw = root / "data" / "raw"
    upstream = "10m" if args.dataset == "2m" else args.dataset
    full_ratings = raw / upstream / Path(DATASETS[upstream][1]).name
    if args.archive or not full_ratings.is_file():
        extract_ratings(upstream, full_ratings, args.archive)
    dest = full_ratings
    if args.dataset == "2m":
        dest = raw / "2m" / full_ratings.name
        if args.archive or not dest.is_file():
            write_subset(full_ratings, dest)
    print(dest.relative_to(root).as_posix())


if __name__ == "__main__":
    main()
