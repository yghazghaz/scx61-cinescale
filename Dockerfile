FROM apache/spark:3.5.6-scala2.12-java17-python3-ubuntu

USER root
RUN --mount=type=bind,target=/build \
    if [ -d /build/.wheelhouse ]; then \
        python3 -m pip install --no-cache-dir --no-index --find-links=/build/.wheelhouse -r /build/requirements.txt; \
    else \
        python3 -m pip install --no-cache-dir -r /build/requirements.txt; \
    fi
USER spark
WORKDIR /workspace
