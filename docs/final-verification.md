# Final verification

The team checkout was checked on 14 December 2026 with Spark 3.5.6 in Docker Desktop. Spark registered `node1`, `node2`, `node3`, `node4`, and `node5`.

```text
PASS  input validation: 100000 ratings, split 80006/19994
PASS  same held-out pairs (scored rows): 19964 and 19964
PASS  RMSE within 0.02: serial 0.920158, spark 0.913757, difference 0.006400
PASS  100k: Spark ALS matches the NumPy baseline on the same held-out pairs
```

The five-worker crossover experiment completed 24 fits. The input files, split, and ALS settings matched within every dataset comparison. [Timing rows](../benchmarks/crossover_results.csv)

The [Spark master screenshot](screenshots/spark-master.png) shows all five workers active after `node5` rejoined following the separate four-worker benchmark. The old `node5` registration remains visible in the history.

The project was also rebuilt from the files in the five upload folders on the same physical machine. The clean Docker build encountered a PyPI certificate error. The host downloaded the pinned wheels and the build retried successfully. All five workers registered, and both sample trainers scored 107 of 107 held-out ratings. Spark reported one driver and executor addresses on `node1` through `node5`.

The course checklist also calls for a fresh run on a second physical machine. The verification above covers the team checkout on one machine.
