# Spark image export failed during parallel Compose builds

- **Symptom.** `docker compose up -d --build` failed with `image "docker.io/library/cinescale-spark:3.5.6": already exists` while exporting the shared image.
- **Hypotheses.** The base image was unavailable, dependency installation failed, or multiple services tried to export to the same image tag.
- **Tests.** The build log showed the Apache Spark base image resolved and NumPy plus threadpoolctl were installed. Three service-specific export steps all targeted `cinescale-spark:3.5.6` and the error came from the export step.
- **Root cause.** The shared Compose service definition assigned both `build` and the same `image` name to every service. Compose exported multiple builds to the same tag.
- **Fix.** The `node0` service builds the image. The workers use that local image with `pull_policy: never`. See the [Compose configuration](../docker-compose.yml).
- **Verification.** `docker compose up -d --build --wait --wait-timeout 120` reported all three containers healthy. The status command listed `node1` and `node2`, and SparkPi received one executor on each worker. [Reproduction and results](checkpoint.md)
- **AI use.** Codex assisted with reading the build logs and changing the Compose configuration. The Docker build, worker registration, and SparkPi run verified the change on the project machine.

## Clean-package build failed certificate validation

- **Symptom.** An empty build context reached PyPI and failed with `SSLCertVerificationError` while resolving NumPy.
- **Hypotheses.** The NumPy pin was unavailable, or the container lacked the certificate chain needed for the package index.
- **Tests.** Host Python downloaded the same pinned NumPy and threadpoolctl wheels for Linux. The retry installed both using the local wheel directory.
- **Fix.** `bash run.sh demo` now downloads pinned wheels on the host if the Docker build fails, then retries the image build using those files. Both download paths retain certificate verification.
- **AI use.** Codex reproduced the failure from the reassembled upload package, added the fallback, and checked the retry with Docker.
