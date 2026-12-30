#!/usr/bin/env bash
# Run on a development host with Docker and network access, not in HA OS.
# This experiment uses only the invented OSM fixture; no private data.
set -euo pipefail

cd "$(dirname "$0")"
prototype_dir="$PWD"
work_dir="$(mktemp -d "$HOME/trackatlas-rp01.XXXXXX")"
printf 'RP01 working directory: %s\n' "$work_dir"
cp synthetic.osm schema.yml "$work_dir/"

echo '1/3: Convert synthetic OSM XML to PBF using Osmium.'
docker run --rm --volume "$work_dir:/data" debian:bookworm-slim sh -ec '
    apt-get update
    apt-get install -y --no-install-recommends osmium-tool
    osmium cat /data/synthetic.osm -o /data/sample.osm.pbf
    osmium fileinfo /data/sample.osm.pbf
'

echo '2/3: Build the local PMTiles archive using Planetiler.'
image="ghcr.io/onthegomap/planetiler:latest"
docker pull "$image"
docker image inspect --format '{{index .RepoDigests 0}}' "$image"
time docker run --rm --network none --volume "$work_dir:/data" "$image" \
    generate-custom --schema=/data/schema.yml --output=/data/sample.pmtiles
test -s "$work_dir/sample.pmtiles"
du -h "$work_dir/sample.osm.pbf" "$work_dir/sample.pmtiles"

echo '3/3: Install isolated browser packages, test and start the preview.'
cd "$prototype_dir"
npm install --ignore-scripts --no-audit --no-fund
npm test
printf '\nOpen http://127.0.0.1:8765 in a browser.\n'
printf 'Press Ctrl+C to stop the preview. Archive retained at %s/sample.pmtiles\n' "$work_dir"
exec npm start -- "$work_dir/sample.pmtiles"
