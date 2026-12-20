FROM ghcr.io/valhalla/valhalla-scripted@sha256:3a25135ec6f548812f558310a64accb5667e4b2668352d2d0a307f4c2e8c9f14

RUN apt-get update \
    && apt-get install -y --no-install-recommends osmium-tool \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /
COPY run.sh /run.sh
RUN chmod 0755 /run.sh
ENTRYPOINT ["/run.sh"]
CMD []
