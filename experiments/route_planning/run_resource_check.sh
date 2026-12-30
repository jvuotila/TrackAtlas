#!/usr/bin/env bash
# Measure the existing wider public Nuuksio sample, never private data.
set -euo pipefail

if [[ $# -ne 1 ]]; then
    echo "Usage: $0 wider-region.osm.pbf" >&2
    exit 1
fi
input_file="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
test -s "$input_file"
cd "$(dirname "$0")"

work_dir="$(mktemp -d "$HOME/trackatlas-rp01-resources.XXXXXX")"
cp schema.yml "$work_dir/"
cp "$input_file" "$work_dir/sample.osm.pbf"
printf 'RP01 resource measurement directory: %s\n' "$work_dir"
docker info --format 'Docker VM: {{.NCPU}} CPUs, {{.MemTotal}} bytes RAM, {{.Architecture}}'
echo 'Disk samples are allocated KiB in the working directory, including input.'
echo 'CPU and RAM readings are sampled, not exact peak measurements.'

image="ghcr.io/onthegomap/planetiler@sha256:b372fa22c37edbe49b34ed7dd01f864ed7d384d9a77f1e2004a361ae81dd74d9"
docker pull "$image"
echo '1/2: Planetiler map build'
started=$SECONDS
container_id="$(docker run -d --network none --volume "$work_dir:/data" "$image" \
    generate-custom --schema=/data/schema.yml --output=/data/sample.pmtiles \
    --bounds=24.35,60.15,24.85,60.45)"
trap 'docker rm -f "$container_id" >/dev/null 2>&1 || true' EXIT
while [[ "$(docker inspect --format '{{.State.Running}}' "$container_id")" == "true" ]]; do
    docker stats --no-stream --format 'CPU={{.CPUPerc}} RAM={{.MemUsage}}' "$container_id" \
        || echo 'Resource sample unavailable (container may have exited).' >&2
    du -sk "$work_dir" || echo 'Disk sample unavailable during build.' >&2
done
build_status="$(docker wait "$container_id")"
docker logs "$container_id" 2>&1
printf 'Map build/monitor elapsed: %s s\n' "$((SECONDS - started))"
if [[ "$build_status" != "0" ]]; then
    echo "Planetiler exited with status $build_status" >&2
    exit 1
fi
test -s "$work_dir/sample.pmtiles"
wc -c "$work_dir/sample.osm.pbf" "$work_dir/sample.pmtiles"
du -sk "$work_dir"
docker rm "$container_id" >/dev/null
trap - EXIT

echo '2/2: Valhalla graph build and routing'
RP01_MEASURE_RESOURCES=1 bash run_valhalla.sh "$input_file" \
    60.308130,24.548231 60.252308,24.513558
