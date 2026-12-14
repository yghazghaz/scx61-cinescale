# Spark ALS crossover

The experiment compares Spark `local[1]` inside `node0` with Spark standalone on five workers. Each worker supplies one executor core and a 1 GiB executor heap. The master, driver, and workers share one Docker Desktop Linux VM with 16 logical CPUs and 6.7 GiB of RAM.

Each configuration fits three fresh Spark applications on the same file, with the same held-out split, rank 10, 10 iterations, regularization 0.1, seed 42, and 10 user and movie blocks. Fit time covers `als.fit` after preparing the input. Session startup, preparation, and scoring are outside that timer. The cluster trials ran first at each size. The CSV records one driver address and five executor addresses per cluster run. [Raw timing rows](../benchmarks/crossover_results.csv)

The assigned sizes use the official MovieLens 100K, 1M and 10M releases. The extra 2M point uses every fifth row of the 10M ratings file through row 10,000,000. Earlier releases differ in rating density and user and movie coverage, so the comparison applies to the specific inputs tested. [Data sources and checksums](../data/README.md)

## Measured fit times

| Ratings | Spark local median (s) | Five-worker Spark median (s) | Test RMSE | Scored ratings |
| ---: | ---: | ---: | ---: | ---: |
| 100,000 | 7.1751 | 11.2761 | 0.913757 | 19,964 |
| 1,000,209 | 9.8154 | 13.6184 | 0.870340 | 199,663 |
| 2,000,000 | 17.0575 | 24.0543 | 0.879487 | 400,218 |
| 10,000,054 | 33.2118 | 45.3885 | 0.817113 | 2,001,479 |

![Median Spark ALS fit time on 100K, 1M, 2M, and 10M ratings](crossover/scaling.png)

Spark local led at all four sizes, including the full 10M release. At each tested size, its slowest fit still finished faster than the quickest five-worker fit. Both modes matched on scored-row count and RMSE at the recorded precision. All 24 fits completed.

The 10M cluster batch ranged from 42.70 s to 95.10 s. The 10M local batch ranged from 32.69 s to 34.55 s. These are fit-time measurements for this shared-host setup. They include Spark task scheduling and factor shuffles along with computation. Both configurations completed the full 10M workload, and the cluster went first at each size, so the reported times also reflect that run order.

## Reproduce

```sh
python data/download.py 100k
python data/download.py 1m
python data/download.py 2m
bash run.sh up
bash run.sh crossover 2m 100k 1m 10m
python benchmarks/plot_results.py --results benchmarks/crossover_repro.csv --docs docs/reproduced-crossover
```

See the benchmark README for PowerShell commands and the chart dependency. [Benchmark instructions](../benchmarks/README.md#five-worker-crossover)
