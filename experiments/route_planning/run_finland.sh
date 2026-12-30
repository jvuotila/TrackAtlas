#!/usr/bin/env bash
# Build the small real-data RP01 sample. Never use private activity files.
# Optionally pass an existing public Finland OSM PBF to avoid redownloading.
set -euo pipefail

if [[ $# -gt 1 ]]; then
    echo "Usage: $0 [existing-finland.osm.pbf]" >&2
    exit 1
fi
if [[ $# -eq 1 ]]; then
    input_file="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
    test -s "$input_file"
fi

cd "$(dirname "$0")"
work_dir="$(mktemp -d "$HOME/trackatlas-rp01-finland.XXXXXX")"
printf 'RP01 Finnish sample working directory: %s\n' "$work_dir"
cp schema.yml "$work_dir/"

if [[ $# -eq 0 ]]; then
    input_file="$work_dir/finland.osm.pbf"
    echo '1/3: Download the public Finland OSM extract (~782 MB).'
    curl --fail --location --retry 2 \
        --output "$input_file" \
        https://download.geofabrik.de/europe/finland-latest.osm.pbf
fi

echo 'Extract a small public Nuuksio sample using Osmium.'
docker run --rm \
    --volume "$input_file:/input/finland.osm.pbf:ro" \
    --volume "$work_dir:/data" \
    debian:bookworm-slim sh -ec '
        apt-get update
        apt-get install -y --no-install-recommends osmium-tool
        osmium extract --strategy=complete_ways -b 24.50,60.25,24.62,60.33 \
            /input/finland.osm.pbf -o /data/sample.osm.pbf
        osmium fileinfo /data/sample.osm.pbf
    '

echo '2/3: Build the local PMTiles archive with the validated candidate image.'
image="ghcr.io/onthegomap/planetiler@sha256:b372fa22c37edbe49b34ed7dd01f864ed7d384d9a77f1e2004a361ae81dd74d9"
docker pull "$image"
time docker run --rm --network none --volume "$work_dir:/data" "$image" \
    generate-custom --schema=/data/schema.yml --output=/data/sample.pmtiles --bounds=24.50,60.25,24.62,60.33
test -s "$work_dir/sample.pmtiles"
du -h "$work_dir/sample.osm.pbf" "$work_dir/sample.pmtiles"

echo '3/3: Test and start the local map preview.'
npm ci --ignore-scripts --no-audit --no-fund
npm test
printf '\nOpen http://127.0.0.1:8765 in a browser.\n'
printf 'Press Ctrl+C to stop the preview. Archive retained at %s/sample.pmtiles\n' "$work_dir"
exec npm start -- "$work_dir/sample.pmtiles"
