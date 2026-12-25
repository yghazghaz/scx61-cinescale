# MovieLens 100K worker scaling on one host

[Fit-time chart](same-host-scaling.png) · [Earlier measurements](worker-scaling.md)

| Workers | Runs | Median fit (s) | Speedup | Efficiency |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 3 | 8.8799 | 1.00× | 100.0% |
| 2 | 3 | 9.0341 | 0.98× | 49.1% |
| 4 | 3 | 9.4702 | 0.94× | 23.4% |

![Measured worker speedup and ideal line](same-host-speedup.png)

All nine runs used the same Docker Desktop Linux VM with 16 logical CPUs and 6.7 GiB RAM. Each worker supplied one executor core and 1 GiB of executor heap. Every run scored 19,964 held-out ratings with RMSE 0.913757.

Speedup divides the one-worker median by the median for each configuration. Efficiency divides that speedup by the worker count. On 100K ratings, Spark scheduling and factor-block shuffles have time costs even when more workers can solve blocks in parallel. The measured speedup combines all these costs and computation.

Run `bash run.sh bench` to reproduce the three worker counts. [Individual timings](../benchmarks/same-host-results.csv)

The [assigned crossover experiment](crossover.md) separately compares one local Spark core with five cluster workers across four dataset sizes.
