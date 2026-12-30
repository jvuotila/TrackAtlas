#!/usr/bin/env bash
set -euo pipefail

export server_threads=2
export serve_tiles=False
# The official helper expects this variable even with a local input file.
export tile_urls=""

countries_json=$(jq -ce '
    (.countries // ["finland"]) | unique |
    select(length > 0 and all(.[]; . == "finland" or . == "sweden" or
                                    . == "norway" or . == "estonia"))
' /data/options.json)
mapfile -t countries < <(jq -r '.[]' <<< "$countries_json")
# Keep the existing Finland graph and use a separate graph for each selection.
if [[ "$countries_json" == '["finland"]' ]]; then
    export path_extension=finland
else
    export path_extension
    path_extension=$(jq -r 'join("-")' <<< "$countries_json")
fi
python3 /map_cache.py
graph="/data/map_cache/$path_extension"
mkdir -p "$graph"
location="/custom_files/$path_extension"
if [[ ! -L "$location" && -d "$location" ]]; then
    rmdir "$location"
fi
ln -sfn "$graph" "$location"

config="$graph/valhalla.json"
if [[ ! -s "$graph/valhalla_tiles.tar" || ! -s "$config" ]]; then
    if [[ ! -s "$graph/selected.osm.pbf" && ! -s "$graph/finland-latest.osm.pbf" ]]; then
        staging=$(mktemp -d "$graph/.download.XXXXXX")
        trap 'rm -rf -- "$staging"' EXIT
        inputs=()
        timestamp=""
        for country in "${countries[@]}"; do
            extract="$staging/$country.osm.pbf"
            curl --fail --location --retry 2 \
                "https://download.geofabrik.de/europe/$country-latest.osm.pbf" -o "$extract"
            inputs+=("$extract")
            if (( ${#countries[@]} > 1 )); then
                snapshot=$(osmium fileinfo -g header.option.osmosis_replication_timestamp "$extract")
                if [[ -z "$snapshot" || ( -n "$timestamp" && "$snapshot" != "$timestamp" ) ]]; then
                    echo "Country extracts come from different snapshots. Retry after Geofabrik finishes publishing updates." >&2
                    exit 1
                fi
                timestamp="$snapshot"
            fi
        done
        if (( ${#inputs[@]} == 1 )); then
            mv "${inputs[0]}" "$graph/selected.osm.pbf"
        else
            # Give Valhalla one input so shared OSM objects are included only once.
            osmium merge "${inputs[@]}" -o "$staging/selected.osm.pbf"
            mv "$staging/selected.osm.pbf" "$graph/selected.osm.pbf"
        fi
        rm -rf -- "$staging"
        trap - EXIT
    fi
    # Rebuild if a previous run stopped before completing the graph archive.
    force_rebuild=True /valhalla/scripts/docker-entrypoint.sh build_tiles
fi

jq '.httpd.service.listen = "tcp://127.0.0.1:8002"' "$config" > "$config.tmp"
mv "$config.tmp" "$config"
python3 /public_map.py &
exec valhalla_service "$config" "$server_threads"
