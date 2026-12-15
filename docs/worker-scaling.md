# Worker scaling

Every number on this page is a median pooled over the rows committed in
[`benchmarks/checkpoint_results.csv`](../benchmarks/checkpoint_results.csv), the same
rows [Earlier checkpoint results](earlier-results.md) reports, so each median can be
traced to the runs behind it. Rank 10, 10 iterations, regularization 0.1, seed 42,
10 user blocks and 10 item blocks were held fixed for every run. Every 100K run
scored 19,964 held-out ratings at RMSE 0.913757 and every 1M run scored 199,663 at
RMSE 0.87034.

| Dataset | Workers | Runs | Median fit (s) | Speedup | Efficiency |
| --- | ---: | ---: | ---: | ---: | ---: |
| 100K | 1 (node1) | 6 | 14.0111 | 1.00x | 100.0% |
| 100K | 2 (node1 and node2) | 9 | 12.1159 | 1.16x | 57.8% |
| 1M | 1 (node1) | 3 | 16.8889 | 1.00x | 100.0% |
| 1M | 2 (node1 and node2) | 3 | 15.0550 | 1.12x | 56.1% |

![Measured worker speedup against the one-worker median](speedup.png)

The chart is drawn by `python3 benchmarks/plot_results.py`, which divides the
one-worker Spark median for 100K by the two-worker median for the same dataset, from
[`benchmarks/results.csv`](../benchmarks/results.csv).

Speedup divides the one-worker median by the median for each configuration, and
efficiency divides that speedup by the worker count, against an ideal 2.00x at two
workers. On 100K ratings the iteration is small, so Spark scheduling and factor-block
shuffles cost time even when more workers can solve blocks in parallel, and the
pooled groups overlap: the nine two-worker runs span 9.3326 s to 13.8084 s and the six
one-worker runs span 11.4481 s to 18.5340 s. The 100K speedup therefore sits inside
the run-to-run noise. The 1M pair is the figure to quote, and it rests on three runs
per group.

The three four-worker rows of 14 December in the same CSV, median 8.1054 s, came from
a 16 vCPU, 6.7 GiB host rather than the 8 vCPU, 31.2 GiB host behind every other row,
so they are not comparable with this table and no four-worker speedup is claimed here.

Run `bash run.sh bench` to reproduce the three worker counts. [Individual timings](../benchmarks/results.csv)

The [assigned crossover experiment](crossover.md) separately compares one local Spark core with five cluster workers across four dataset sizes.
