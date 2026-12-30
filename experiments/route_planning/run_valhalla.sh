#!/usr/bin/env bash
# Build a disposable graph from public/synthetic PBF and probe three profiles.
# Run on a development host only. No private GPX or existing graph is used.
set -euo pipefail

if [[ $# -lt 3 || $(( ($# - 1) % 2 )) -ne 0 ]]; then
    echo "Usage: $0 sample.osm.pbf start-lat,lon end-lat,lon [start-lat,lon end-lat,lon ...]" >&2
    exit 1
fi

input_file="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
test -s "$input_file"
shift
cd "$(dirname "$0")"

work_dir="$(mktemp -d "$HOME/trackatlas-rp01-valhalla.XXXXXX")"
cp "$input_file" "$work_dir/sample.osm.pbf"
printf 'RP01 Valhalla graph directory: %s\n' "$work_dir"

image="ghcr.io/valhalla/valhalla-scripted@sha256:3a25135ec6f548812f558310a64accb5667e4b2668352d2d0a307f4c2e8c9f14"
echo 'Starting disposable Valhalla on local port 8767.'
docker pull "$image"
started=$SECONDS
container_id="$(docker run -d \
    --publish 127.0.0.1:8767:8002 \
    --volume "$work_dir:/custom_files" \
    --env tile_urls="" --env serve_tiles=True --env server_threads=2 \
    "$image")"
trap 'docker rm -f "$container_id" >/dev/null 2>&1 || true' EXIT

echo 'Waiting for graph build and status endpoint.'
ready=false
for attempt in $(seq 1 180); do
    if [[ "${RP01_MEASURE_RESOURCES:-0}" == "1" ]]; then
        docker stats --no-stream --format 'CPU={{.CPUPerc}} RAM={{.MemUsage}}' "$container_id" \
            || echo 'Resource sample unavailable.' >&2
        du -sk "$work_dir" || echo 'Disk sample unavailable during build.' >&2
    fi
    if curl --fail --silent --max-time 2 http://127.0.0.1:8767/status; then
        printf '\n'
        ready=true
        break
    fi
    if [[ "$(docker inspect --format '{{.State.Running}}' "$container_id")" != "true" ]]; then
        echo 'Valhalla container exited before becoming ready.' >&2
        break
    fi
    sleep 2
done

docker logs --tail 40 "$container_id" 2>&1
if [[ "$ready" != "true" ]]; then
    echo 'Valhalla did not become ready. See the container log above.' >&2
    exit 1
fi
if [[ "${RP01_MEASURE_RESOURCES:-0}" == "1" ]]; then
    printf 'Valhalla ready/monitor elapsed: %s s\n' "$((SECONDS - started))"
fi

echo 'Comparing motorcycle routing profiles:'
probe_status=0
while [[ $# -gt 0 ]]; do
    printf '\nTest route: %s -> %s\n' "$1" "$2"
    python3 probe_valhalla.py "$1" "$2" --port 8767 || probe_status=$?
    shift 2
done
if [[ "${RP01_MEASURE_RESOURCES:-0}" == "1" ]]; then
    echo 'Valhalla service after route requests:'
    docker stats --no-stream --format 'CPU={{.CPUPerc}} RAM={{.MemUsage}}' "$container_id"
    wc -c "$work_dir/valhalla_tiles.tar"
    du -sk "$work_dir"
fi
if [[ "$probe_status" -ne 0 ]]; then
    docker logs --tail 40 "$container_id" 2>&1
fi
printf 'Graph files retained in %s; the disposable container will be removed.\n' "$work_dir"
du -sh "$work_dir"
exit "$probe_status"
