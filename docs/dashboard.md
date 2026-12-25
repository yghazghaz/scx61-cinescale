# CineScale control dashboard

Start Docker Desktop, then launch the dashboard from the repository root. The dashboard uses host Python and the Docker CLI. It runs on loopback port `8765`.

```text
python src/dashboard/server.py
```

For the existing demo cluster named `cinescale-extension`, set the same Compose project and Spark master UI port used to start that cluster.

```text
python src/dashboard/server.py --project cinescale-extension --spark-port 18186
```

Open [CineScale Control](http://127.0.0.1:8765). Choose one to five **Workers** and select **Apply workers** to start or resize the cluster. The sample demo runs both models on the bundled data. The correctness check downloads MovieLens 100K when needed. Open **Spark Master UI** to inspect executors.

Choose **Local vs. cluster**, **Local Spark**, or **Cluster only**, then select a dataset and run the benchmark. The dashboard applies the selected cluster count when needed. Local mode runs in `node0` with one Spark core. In comparison mode both sides use the same dataset and ALS settings. Use one fit per mode for a quick demo or three for a median. **Latest benchmark** shows fit time, RMSE, and scored ratings. Each run saves a separate CSV under `benchmarks/dashboard_runs/`, and the recorded performance panels use the committed benchmark files. Keep the dashboard terminal open while a job runs.

To repeat the presentation sequence, prepare MovieLens 2M and choose **3 fits** with default locality. Run **Cluster only** with **3 workers**, then **5 workers**, then **Local Spark**. Compare the three saved CSV files. Timings vary across sessions.

Use **Set cluster locality wait to 0 seconds** to test immediate task placement on this shared host. The control applies to cluster fits only. The saved CSV notes the setting, and the latest benchmark labels the run when enabled. [Measured 2M locality experiment](locality-experiment.md)

If a Docker build has a certificate problem, run `bash run.sh up` once with the same Compose project and Spark UI port in the environment. That command can retry with pinned host-downloaded wheels. Reload the dashboard afterward.
