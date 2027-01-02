FROM ghcr.io/valhalla/valhalla-scripted@sha256:3a25135ec6f548812f558310a64accb5667e4b2668352d2d0a307f4c2e8c9f14

RUN apt-get update \
    && apt-get install -y --no-install-recommends osmium-tool python3 tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /
COPY map_cache.py /map_cache.py
COPY graph_lifecycle.py /graph_lifecycle.py
COPY public_map.py /public_map.py
COPY pavement_source.py /pavement_source.py
COPY condition_estimate.py /condition_estimate.py
COPY config.yaml /trackatlas-app-config.yaml
COPY run.sh /run.sh
RUN python3 -m py_compile /map_cache.py /graph_lifecycle.py /public_map.py /pavement_source.py /condition_estimate.py \
    && chmod 0755 /run.sh
ENTRYPOINT ["/run.sh"]
CMD []
