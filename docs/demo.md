# CineScale demo

[Watch the 3:36 narrated walkthrough](demo.mp4). It uses the captured Spark master screen and verified correctness and fit-time results.

The course submission calls for a voiced screen recording and a public-view YouTube or Google Drive link. The local MP4 is ready to review as a fallback. Record the live terminal and Spark UI for the course version, upload it from the team's account, and replace the demo link in the README with the public-view URL.

| Part | What to show |
| --- | --- |
| Problem and system | Present the [architecture](architecture.png) and the local-versus-cluster question. |
| Startup | Run `docker compose up -d --build --wait` and `bash run.sh status`. Show the five workers in the master UI. |
| Correctness | Run `bash run.sh run` for the sample, then `bash run.sh test --dataset 100k --ratings data/raw/100k/u.data` after downloading MovieLens 100K. |
| Results | Show the [crossover chart](crossover.md) and the [worker-speedup chart](speedup.png). |
| Debugging | Show the image-build collision, the shared image fix, and the verification in the [failure report](FAILURE_LOG.md). |
