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
countries=()
while IFS= read -r country; do
    countries+=("$country")
done < <(jq -r '.[]' <<< "$countries_json")
# Keep the existing Finland graph and use a separate graph for each selection.
if [[ "$countries_json" == '["finland"]' ]]; then
    export path_extension=finland
else
    export path_extension
    path_extension=$(jq -r 'join("-")' <<< "$countries_json")
fi
python3 /map_cache.py
graph="/data/map_cache/$path_extension"
python3 /graph_lifecycle.py recover "$path_extension"
location="/custom_files/$path_extension"
if [[ ! -L "$location" && -d "$location" ]]; then
    rmdir "$location"
fi
ln -sfn "$graph" "$location"

# A graph request is consumed once and applies only to the selected countries.
# Build via the stable logical location while the old graph remains untouched.
request=$(jq -r '.routing_graph_request // ""' /data/options.json)
if [[ -n "$request" ]] && python3 /graph_lifecycle.py claim "$path_extension" "$request"; then
    candidate="/data/map_cache/.graph-build-$path_extension"
    IFS=: read -r action requested_selection digest nonce <<< "$request"
    case "$request" in
        update:*)
            if python3 /graph_lifecycle.py prepare "$path_extension" "$digest"; then
                ln -sfn "$candidate" "$location"
                if force_rebuild=True /valhalla/scripts/docker-entrypoint.sh build_tiles \
                    && jq -e 'type == "object"' "$candidate/valhalla.json" >/dev/null \
                    && tar -tf "$candidate/valhalla_tiles.tar" >/dev/null \
                    && ! grep -Fq "$candidate" "$candidate/valhalla.json"; then
                    python3 /graph_lifecycle.py publish "$path_extension" || echo "Graph publication requires inspection." >&2
                else
                    echo "Graph build failed; retaining existing graph." >&2
                fi
                ln -sfn "$graph" "$location"
            fi
            ;;
        rollback:*)
            python3 /graph_lifecycle.py rollback "$path_extension" "$digest" || echo "Graph rollback failed." >&2
            ;;
    esac
    python3 /graph_lifecycle.py recover "$path_extension"
fi
config="$graph/valhalla.json"
if [[ ! -s "$graph/valhalla_tiles.tar" || ! -s "$config" ]]; then
    if [[ -f "/data/.trackatlas-graph-$path_extension.json" ]]; then
        echo "Managed routing graph missing; stage an extract and explicitly request a build." >&2
        exec python3 /public_map.py
    fi
    mkdir -p "$graph"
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

python3 /graph_lifecycle.py record "$path_extension"

# Do not replace an already configured graph file during an ordinary restart.
if ! jq -e '.httpd.service.listen == "tcp://127.0.0.1:8002"' "$config" >/dev/null; then
    jq '.httpd.service.listen = "tcp://127.0.0.1:8002"' "$config" > "$config.tmp"
    mv "$config.tmp" "$config"
fi
python3 /public_map.py &
exec valhalla_service "$config" "$server_threads"
