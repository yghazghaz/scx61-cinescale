# Ratings data

The offline run uses the synthetic [sample](sample/README.md). For real ratings, download the GroupLens release from the project root using `bash data/download.sh 100k` (or `python data/download.py 100k` in PowerShell). Use the dataset key and ratings path below with `src/serial/train.py`.

| Key | Official release | Ratings | Archive size | Ratings path |
| --- | --- | ---: | ---: | --- |
| `100k` | [MovieLens 100K](https://grouplens.org/datasets/movielens/100k/) | 100,000 | 5 MB | `data/raw/100k/u.data` |
| `1m` | [MovieLens 1M](https://grouplens.org/datasets/movielens/1m/) | 1,000,209 | 6 MB | `data/raw/1m/ratings.dat` |
| `2m` | Systematic subset of MovieLens 10M | 2,000,000 | Uses 10M archive | `data/raw/2m/ratings.dat` |
| `10m` | [MovieLens 10M](https://grouplens.org/datasets/movielens/10m/) | 10,000,054 | 63 MB | `data/raw/10m/ratings.dat` |
| `25m` | [MovieLens 25M](https://grouplens.org/datasets/movielens/25m/) | 25,000,095 | 250 MB | `data/raw/25m/ratings.csv` |

Run `python data/download.py 2m` to obtain the full 10M ratings file and create the 2M subset. The subset takes ratings on lines 5, 10, and so on through line 10,000,000 from the official 10M `ratings.dat`. This samples throughout the release while keeping the original user IDs, item IDs, rating scale, and timestamps. Use the same subset file in both Spark modes. Its SHA-256 is `cf5ffb727f0974770266405683c9b02c5b41e1772d97a74e255c91f009ac0c1b`.

The downloader verifies the archive checksum before extraction. If you already have the official ZIP, use `python data/download.py 2m --archive /path/to/ml-10m.zip`. Checksums come from [GroupLens for 10M](https://grouplens.org/datasets/movielens/10m/) and [TensorFlow Datasets for 100K, 1M, and 25M](https://github.com/tensorflow/datasets/blob/master/tensorflow_datasets/url_checksums/movielens.txt).

See each release README for its usage license. Keep downloaded files and generated subsets under the ignored `data/raw/` directory. The 100K, 1M, and 10M research licenses require attribution, restrict redistribution, and require permission for commercial use. Cite [Harper and Konstan (2015)](https://doi.org/10.1145/2827872) when reporting results.
