# Development-only conversion tools. The resulting image is not distributed.
FROM ghcr.io/protomaps/go-pmtiles:v1.29.1@sha256:7095e0e53e2940b6fa055611f6cd48386df6bba33fb1e5bf284f72bb42e323c2 AS pmtiles
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends gdal-bin python3 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=pmtiles /go-pmtiles /usr/local/bin/pmtiles
ENV PYTHONDONTWRITEBYTECODE=1
