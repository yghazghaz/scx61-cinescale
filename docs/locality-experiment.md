# MovieLens 2M locality follow-up

The five-worker cluster led the follow-up session with Spark's default locality wait. Its median ALS fit was 12.0248 s, compared with 23.2406 s on one local Spark core. This is a separate session from the original [four-size crossover chart](crossover.md).

| Configuration | Fits | Median fit (s) | Measured range (s) |
| --- | ---: | ---: | ---: |
| Local Spark, one core | 3 | 23.2406 | 17.5448–34.0500 |
| Five workers, default locality wait | 3 | 12.0248 | 11.2342–40.3161 |
| Five workers, zero locality wait | 3 | 14.4890 | 13.2821–24.7762 |

The nine fresh applications used the same MovieLens 2M input, rank, split seed, regularization, block counts, and iterations on the same Docker host. The variant order rotated across rounds. Each run scored 400,218 held-out ratings at RMSE 0.879487. The timer measures `als.fit` after input preparation. [Individual timing rows](../benchmarks/locality_experiment.csv)

Spark can delay scheduling briefly to place a task near its data. Setting the wait to zero lets Spark schedule immediately. The default setting had the lower median here, and its slowest run exceeded the slowest run in either other configuration. This session supports keeping Spark's default wait for the presentation and reporting the wide variance. [Spark tuning guide](https://spark.apache.org/docs/3.5.6/tuning.html#data-locality)

To reproduce from the [dashboard](dashboard.md), select **MovieLens 2M**, **5 workers**, **Local vs. cluster**, and **3 fits**. Leave the locality control at its default for the first comparison. To test the alternative, choose **Cluster only** and enable **Set cluster locality wait to 0 seconds**.
