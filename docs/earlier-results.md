# Earlier checkpoint results

Every timing below was produced on the team's machine, inside the Compose cluster
from this repository, with rank 10, 10 iterations, regularization 0.1, seed 42,
10 user blocks and 10 item blocks held fixed for every run. Local mode runs one
core. Cluster mode runs against `spark://node0:7077` with one core and 1g of
memory per executor, and all containers run on one physical host.

Each median is pooled over every row in `benchmarks/checkpoint_results.csv` for that
dataset, mode and worker count, not taken from a single session, and the Runs
column says how many runs it rests on. The cache timings come from
`benchmarks/cache_results.csv`.

### MovieLens 100K and 1M in three modes

| Dataset | Mode | Registered workers | Runs | Median fit (s) | Min (s) | Max (s) | Test RMSE | Scored rows |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 100K | Spark local mode, one core | none | 6 | 11.1012 | 9.5972 | 13.9483 | 0.9138 | 19,964 |
| 100K | Cluster | 1 (node1) | 6 | 14.0111 | 11.4481 | 18.5340 | 0.9138 | 19,964 |
| 100K | Cluster | 2 (node1 and node2) | 9 | 12.1159 | 9.3326 | 13.8084 | 0.9138 | 19,964 |
| 1M | Spark local mode, one core | none | 3 | 19.7914 | 15.0300 | 21.9645 | 0.8703 | 199,663 |
| 1M | Cluster | 1 (node1) | 3 | 16.8889 | 16.8462 | 19.7280 | 0.8703 | 199,663 |
| 1M | Cluster | 2 (node1 and node2) | 3 | 15.0550 | 14.9552 | 20.2018 | 0.8703 | 199,663 |

The answer these rows give is a crossover: at 100K local mode is the faster way
to run, and at 1M the cluster wins by 1.31x wall time, 15.0550 s against
19.7914 s.

Worker scaling against the one-worker median is 1.16x at two workers on 100K,
14.0111 s down to 12.1159 s, and 1.12x on 1M, 16.8889 s down to 15.0550 s,
against an ideal 2.00x.

Local against cluster, 100K: local 11.1012 s, one cluster worker 14.0111 s, two
cluster workers 12.1159 s, so local is ahead of both cluster configurations and
one remote worker is 1.26x slower than local. Local against cluster, 1M: local
19.7914 s, one cluster worker 16.8889 s, two cluster workers 15.0550 s, so even
one remote worker is 1.17x faster than local, and the smallest tested dataset
where the cluster median beats the local median is 1M.

See [the final worker scaling report](worker-scaling.md),
now with a series for 100K and a series for 1M, and
[docs/scaling.png](scaling.png) for median fit time by dataset size, now with
local, one-worker and two-worker cluster points at both 100K and 1M, so the
crossover between the two datasets is visible on the chart.

The earlier runs scored 19,964 ratings at 0.913757 RMSE on 100K and 199,663 ratings at 0.87034 RMSE on 1M, with matching values across modes at the recorded precision.

### Why the cluster wins at 1M and not at 100K

At one worker the cluster has no extra parallelism to offer, so the only things
that change are where the work happens and what crosses the network. In local
mode the driver and the only executor share one JVM and one filesystem, so
factor blocks never leave memory. On the cluster the driver in node0 ships tasks
to node1 and exchanges factor blocks with it over the Docker bridge, so every
iteration pays serialization and network on top of the solve.

At 100K the iteration is small, so there is not enough work in an iteration to
absorb the cost of shipping tasks and factor blocks, and the overhead outweighs
whatever the remote executor gives back. At 1M the same fit carries ten times
the ratings, 800,505 training rows against 80,006, while the number of factor
blocks exchanged per iteration is set by the rank and the block counts rather
than by dataset size, so the per-iteration overhead stays roughly the same size
while the per-iteration work grows. The overhead's share of each iteration
falls, and one remote worker ends up 1.17x faster than local and two 1.31x
faster. These rows cannot separate serialization from network from the separate
JVM's own garbage collection and JIT behaviour, so that is the shape of the
effect, not a measured split of it.

The 100K ordering is not stable, though. The two-worker cluster group spans
9.3326 s to 13.8084 s across nine runs and the local group spans 9.5972 s to
13.9483 s across six, so the two ranges almost entirely overlap. A faster
cluster session at 100K is inside that noise: the 100K cluster advantage is not
reproducible run to run, and the earlier 1.57x worker-scaling figure came from
three runs in one session and does not survive pooling. The 1M conclusion is the
one that survives, and it is still thin: three runs per group, and the local
group's fastest run of 15.0300 s sits inside the two-worker group's range up to
20.2018 s. Treat 1.31x as the direction to trust rather than a precise figure.

### Correctness

`tests/test_correctness.py` on 100K prints PASS on all eight checks. Spark and the
NumPy baseline hold out the same 19,994 pairs from the same 80,006 training rows,
score the same 19,964 of them, and land at RMSE 0.913757 against 0.920158, a
difference of 0.0064 inside the 0.02 tolerance.

### Cached against uncached input at 1M

Cluster, two workers, 800,505 training rows in 2 partitions, three fits per mode,
one untimed warm-up fit before each batch so that class loading and JIT are not
credited to whichever mode happens to run second. The same command ran twice in a
row. Both batches are in `benchmarks/cache_results.csv`, and they are reported
separately rather than averaged, because two consecutive batches on one machine
cannot be separated from the machine's own drift.

**Batch 1, immediately after an image rebuild, cold page cache.** Untimed warm-up
21.113 s.

| Phase | Uncached (s) | Cached (s) |
| --- | ---: | ---: |
| Cache setup | 0 | 4.9738 |
| Fit 1 | 14.1628 | 8.6645 |
| Fit 2 | 12.1364 | 9.6537 |
| Fit 3 | 11.7712 | 10.2441 |
| Batch total | 38.0704 | 33.5361 |

**Batch 2, same command, warm machine.** Untimed warm-up 16.774 s.

| Phase | Uncached (s) | Cached (s) |
| --- | ---: | ---: |
| Cache setup | 0 | 3.8124 |
| Fit 1 | 11.2766 | 5.8167 |
| Fit 2 | 9.1705 | 5.5729 |
| Fit 3 | 8.2816 | 5.3918 |
| Batch total | 28.7288 | 20.5938 |

Both batches repay the setup cost inside the first fit. In batch 1 the fits save
9.5081 s between them against a 4.9738 s setup, and the cached batch finishes
4.5343 s ahead, 11.9% of the uncached batch. In batch 2 the fits save 11.9474 s
against a 3.8124 s setup, and the cached batch finishes 8.1349 s ahead, 28.3% of
the uncached batch.

The per-fit saving decays in both batches. Batch 1: 5.4983 s, 2.4827 s, 1.5271 s.
Batch 2: 5.4599 s, 3.5976 s, 2.8898 s. Whatever caching buys, it buys most of it on
the first fit.

Batch 2 is the cleaner measurement. The machine had already run the whole batch
once, so both modes met the same warm I/O conditions instead of the cold page cache
that batch 1 hit right after a rebuild, and batch 1's first uncached fit of 14.1628 s
carries first-touch reads that its own later fits do not. A warm page cache helps the
uncached mode most, because it re-reads the ratings on every fit, so batch 2 is the
harder test for caching, and caching still won by the larger margin.

### Limits of these results

- Everything ran on one physical host in Docker, so the cluster shares CPU, RAM
  and disk with the local run it is compared against. The comparison holds for this
  setup only.
- The pooled groups are uneven and wide. The 100K two-worker group spans 9.3326 s
  to 13.8084 s over nine runs and the 100K local group spans 9.5972 s to 13.9483 s
  over six, so the 100K ordering sits inside the noise and nothing is claimed from
  it. The 100K one-worker group is the widest of the three, 11.4481 s to
  18.5340 s, so its median is the least stable number in the table. Each 1M group
  rests on three runs. Only the 1M comparison is claimed, and only as a direction.
- The cache experiment covers 1M with three fits, run twice. It does not show what
  happens over ten fits, at 10M, or with more executor memory, and the two batches
  are not averaged because they cannot be separated from machine drift.
- A faster cluster run is a timing crossover. No capacity limit or hardware claim
  follows from it.
