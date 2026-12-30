# RP01: local vector map feasibility spike

This is a development-only experiment, not a feature of the integration.
Use only public OSM extracts or the invented network in `synthetic.osm`.
No activity vault, private geometry, third-party map request or persistent
browser storage is involved. Keep generated data outside the repository.

## Quick start: synthetic map on Docker Desktop

With Docker Desktop running and Node/npm available, open a normal Terminal
in the repository root and run:

```sh
bash experiments/route_planning/run_synthetic.sh
```

This creates a new working directory in the user's home directory, converts
the invented OSM fixture with a disposable Osmium container, builds PMTiles,
installs the isolated browser dependencies and starts the loopback preview.
It downloads the required public container images and packages. No separate
host Java or Osmium installation is required. Stop with Ctrl+C; the output
archive remains available for further tests. This convenience script has
only been syntax-checked in the restricted tool environment; the Docker
build and browser checks still require execution on the development host.

## Quick start: small real Finnish map

After completing the synthetic run, stop its preview with Ctrl+C and run
the following from the repository root:

```sh
bash experiments/route_planning/run_finland.sh
```

This downloads the public Finland extract (~782 MB), crops a small fixed
Nuuksio area using Osmium in Docker, builds vector tiles with the exact
Planetiler image used for the successful synthetic test, installs the
isolated locked npm dependencies and starts the same local preview. To
reuse an existing public Finland PBF, pass its path as the only argument.
The full input and sample artifacts remain outside Git. This is a small
regional test, not yet a whole-country build or a complete basemap.

## 1. Prerequisites and public input

Use a machine with Internet access for the initial tool/data downloads,
Docker (or a compatible Planetiler Java/native distribution), Node.js,
npm, and Osmium. The preview binds only to IPv4 loopback on port 8765.
Do not expose it on the LAN or use it for personal data.

In the project root:

```sh
ROOT="$PWD"
WORK="$(mktemp -d)"
printf 'Working directory: %s\n' "$WORK"
mkdir -p "$WORK/map" "$WORK/valhalla"
cp experiments/route_planning/schema.yml "$WORK/map/"
```

Choose one of these inputs. The synthetic network deliberately has a shorter
gravel road and a longer paved alternative, different track grades, a path,
an unknown surface and restricted barriers. It is not a real map.

```sh
osmium cat experiments/route_planning/synthetic.osm -o "$WORK/map/sample.osm.pbf"
```

For the real-data test, use a small public Finnish extract instead. For
example, crop the Geofabrik Finland source to a rural sample in the Nuuksio
area. This is a fixed public test location, not the user's location.
If a Finland PBF already exists, use that file instead of downloading again.

```sh
curl --fail --location --retry 2 \
  https://download.geofabrik.de/europe/finland-latest.osm.pbf \
  -o "$WORK/finland.osm.pbf"
osmium extract --strategy=complete_ways -b 24.50,60.25,24.62,60.33 \
  "$WORK/finland.osm.pbf" -o "$WORK/map/sample.osm.pbf"
osmium fileinfo "$WORK/map/sample.osm.pbf"
```

Keep a separate working directory per test input. Record the source date
and checksum for the public extract. Never upload the synthetic fixture
to OpenStreetMap.

## 2. Build the public PMTiles archive

The candidate schema keeps independent surface/purpose/condition/access
attributes and emits road lines, barriers, woodland/farmland and water.
It is intentionally not a complete basemap (no place labels, building
layer, comprehensive land cover or production zoom tuning).

Following the [Planetiler custom schema documentation](https://github.com/onthegomap/planetiler/blob/main/planetiler-custommap/README.md),
use its stable image and record the actual image digest. The following
recipe is pending execution in the restricted development environment.
Build without network access after bringing in the image and input.

```sh
docker pull ghcr.io/onthegomap/planetiler:latest
docker image inspect --format '{{index .RepoDigests 0}}' ghcr.io/onthegomap/planetiler:latest
time docker run --rm --network none \
  -v "$WORK/map:/data" ghcr.io/onthegomap/planetiler:latest \
  generate-custom --schema=/data/schema.yml --output=/data/sample.pmtiles
du -h "$WORK/map/sample.osm.pbf" "$WORK/map/sample.pmtiles"
du -sh "$WORK/map"
```

Record peak disk usage during the build as well as output size (the latter
does not measure temporary storage). Watch container peak memory/CPU using
Docker stats or host tools, and record wall time, hardware and tool versions.
If using a native Planetiler distribution or JAR, use the same schema with
`--osm_path="$WORK/map/sample.osm.pbf"` and a temporary output/work directory
outside the source tree. Consult the selected version's argument help.

## 3. Preview and validate the map

Install the isolated candidate browser dependencies and run the preview:

```sh
cd "$ROOT/experiments/route_planning"
npm install --ignore-scripts
npm test
npm start -- "$WORK/map/sample.pmtiles"
```

Open http://127.0.0.1:8765 in a browser. The preview includes local
MapLibre and PMTiles assets; there are no external fonts, sprites or
basemap URLs. Surface color, track/path dash patterns and the gate toggle
are independent. Click a road or barrier to inspect its mapped attributes.
Missing tags are unknown, not claims about the legal or physical status.
The public map tile archive is delivered by HTTP byte ranges (206); the
server only exposes explicit public assets. It is not an authenticated HA
endpoint or a production tile service.

Check:

- Confirm rendered paved/gravel/unknown roads, different track/path patterns,
  gates, locked status, access and track grades against the actual source tags.
- Pan/zoom, toggle gates, change light/dark style and inspect properties on a
  representative desktop and touch/mobile viewport. The synthetic issue
  cases must be checked as synthetic, not as evidence about Finnish roads.
- Inspect Network for external requests, HTTP 206 archive reads and transferred
  bytes; test offline after dependencies and tiles are available. Record
  initial map-ready duration shown in the status area, pan/zoom latency and
  browser memory. The displayed counts are rendered features, not distances
  or unique OSM objects.
- Run the live browser smoke test with Playwright/Chromium installed in the
  project test environment, while the local preview is running, in another terminal in the project root:

```sh
python -m experiments.route_planning.browser_check
```

Browser emulation is not a HA Companion App or real-device compatibility
claim. The smoke test is separate from the socket-free Node tests.

## 4. Probe the actual Valhalla engine

A convenience launcher builds a disposable graph from a specified public
PBF, waits for the loopback status endpoint on port 8767, runs the probe
and removes its own container on exit. Run from the repository root in a
separate terminal; the vector map preview can remain open.

```sh
bash experiments/route_planning/run_valhalla.sh /path/to/synthetic/sample.osm.pbf \
  60.290,24.545 60.290,24.575
```

For the real Nuuksio sample, first try two points along the same mapped
asphalt road, Nuuksiontie: 60.308130,24.548231 and 60.303738,24.550413.
These are public test points, not user locations. The earlier destination
60.252308,24.513558 (Nupurintie) returned Valhalla 442 for all profiles;
the regional extract may omit the connecting roads. Actual routing/access
and alternate roads remain to be verified.

The short same-road test succeeded. To test the original longer route
with a wider regional graph, reuse the public Finland PBF downloaded by
`run_finland.sh`. Set `FINLAND_PBF` to its actual absolute path first.
The wider bounding box includes surrounding roads and does not change the
existing small vector map or the source PBF.

```sh
RP01_REGION="$(mktemp -d "$HOME/trackatlas-rp01-routing-region.XXXXXX")"
docker run --rm \
  --volume "$FINLAND_PBF:/input/finland.osm.pbf:ro" \
  --volume "$RP01_REGION:/data" \
  debian:bookworm-slim sh -ec '
    apt-get update
    apt-get install -y --no-install-recommends osmium-tool
    osmium extract --strategy=complete_ways -b 24.35,60.15,24.85,60.45 \
      /input/finland.osm.pbf -o /data/sample.osm.pbf
    osmium fileinfo /data/sample.osm.pbf
  ' && bash experiments/route_planning/run_valhalla.sh \
    "$RP01_REGION/sample.osm.pbf" \
    60.308130,24.548231 60.252308,24.513558
```

Build a disposable Valhalla graph from the same public sample. Do not copy
or modify an existing user's graph or activity data. The image digest below
is the one currently used by `custom_components/trackatlas/valhalla_finland/Dockerfile`.
The [Valhalla container documentation](https://github.com/valhalla/valhalla/blob/master/docker/README.md)
describes the local-input build. Use a disposable container and only a
loopback host port. Stop it after the experiment.

```sh
cp "$WORK/map/sample.osm.pbf" "$WORK/valhalla/"
docker run --rm --name trackatlas-rp01-valhalla \
  -p 127.0.0.1:8002:8002 \
  -v "$WORK/valhalla:/custom_files" \
  -e tile_urls="" -e serve_tiles=True -e server_threads=2 \
  ghcr.io/valhalla/valhalla-scripted@sha256:3a25135ec6f548812f558310a64accb5667e4b2668352d2d0a307f4c2e8c9f14
```

Wait for the local graph and /status to be ready. For the synthetic fixture:

```sh
python3 experiments/route_planning/probe_valhalla.py 60.290,24.545 60.290,24.575
```

For the real extract choose two mapped public points within the coverage.
Compare baseline, avoid-unpaved and adventure profiles. The probe reports
route length/time and counts of returned trace edge attributes (not distance
percentages or original OSM tags). It uses an edge-walk trace of the route,
not a new GPS trace or public API. If edge-walk fails, do not infer surface
composition. Even a successful trace does not prove a strict gravel-only
profile or known-only surface constraints. Compare original OSM tags, snap
positions, one-way/access restrictions and route geometry manually on the
synthetic cases. Repeat with the start/end reversed, across the restricted
gate, and where only an unknown/forbidden road is available. Record actual
engine behavior and failures before deciding on custom costing or another
engine.

## 5. License and deployment review

Candidates only; no production dependency or integration changes:

- [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js/blob/main/LICENSE.txt):
  BSD-3-Clause, map renderer; candidate version 5.24.0 (prior spike).
- [PMTiles](https://github.com/protomaps/PMTiles/blob/main/LICENSE): BSD-3-Clause
  implementation, CC0 specification; candidate version 4.5.0, range-based
  delivery of public vector tiles.
- [Planetiler](https://github.com/onthegomap/planetiler/blob/main/LICENSE):
  Apache-2.0, generates tiles using a custom schema. Exact build version/digest
  and transitive notices require confirmation.
- [Valhalla](https://github.com/valhalla/valhalla/blob/master/LICENSE):
  MIT, existing local graph/route candidate.
- [OSM data](https://www.openstreetmap.org/copyright): ODbL attribution and
  distribution obligations apply to public derived data. No OSM data or
  third-party binaries are committed by this spike. Review transitive licenses
  and preserve notices before shipping bundles or distributing tile archives.

Map assets are public and reproducible; do not put private history in PMTiles.
Use the separate app cache and backup policy in ROUTE_PLANNING.md for
production. The local development web server does not establish HA OS
deployment, authorization, backup, or restore compatibility.

## 6. Status and reproducible checks

From the repository root, without Internet or npm packages:

```sh
node --test experiments/route_planning/prototype.test.mjs
python3 -m unittest experiments.route_planning.test_probe
```

As of 2026-12-29 the tool session on macOS ARM64 has Node 26.15.1 and Python
3.9.6; the existing TrackAtlas environment also supplied Ruff. Geofabrik
DNS resolution failed, Java had no runtime, Docker/Osmium/Valhalla were not
available, no MapLibre/PMTiles packages were installed (offline npm resolution returned ENOTCACHED), and IPv4 loopback
socket bind/connect were denied. Therefore only the socket-free tests, YAML
structure check, Python lint and JS syntax checks could run. The real PBF
build, actual PMTiles decoding, browser check, resource measurements, and
real Valhalla routing remain unverified. RP01 is not complete.

### 2026-12-29 synthetic run evidence (maintainer's Mac)

- Osmium 1.15.0 converted the 13-node/7-way XML to a 633-byte PBF.
- Planetiler 0.12.0-SNAPSHOT,
  image `sha256:b372fa22c37edbe49b34ed7dd01f864ed7d384d9a77f1e2004a361ae81dd74d9`,
  produced a 26,594-byte PMTiles v3 archive (57 addressed tiles, z8–16).
  Reported build time 0.5 s; Docker command wall time 1.294 s. The
  offline container emitted a nonfatal hostname-resolution logging
  error but completed the build successfully.
- npm installed the version-pinned packages and generated the lockfile;
  all five Node tests passed on the host. The maintainer's browser
  screenshot shows all road styles and the three barrier symbols.
- Independently decoded the actual archive at z16 using pmtiles and the
  installed MapLibre MVT decoder dependencies. All seven road attribute
  combinations and three barrier combinations were retained, including
  missing surface, private access, explicit motor_vehicle=no, grade1/2/4,
  smoothness and locked=yes. Both MapLibre style variants produced zero
  errors with validateStyleMin.
- Real Finnish data, toggle/zoom/mobile browser smoke tests, network
  capture, peak CPU/RAM/temp disk, Valhalla and HA OS remain unverified.

### 2026-12-29 real Nuuksio sample evidence (maintainer's Mac)

- Full Finland PBF: 782,241,041 bytes, downloaded in 35 s. Osmium 1.15.0
  cropped the regional test to 864,670 bytes. The same pinned Planetiler
  image wrote a 1,365,290-byte PMTiles v3 archive (1,419 addressed tiles,
  z8–16), reported 0.9 s build and 1.425 s Docker wall time.
- The maintainer's browser screenshot shows roads, tracks, paths, lakes,
  woodland and gates. Its status reports initial map readiness in 323 ms,
  2,245 rendered road features and 44 barrier features in view (not
  unique road or barrier counts). All five Node tests passed.
- Decoded the actual archive at z16: 4,268 road tile-feature occurrences
  (2,367 distinct MVT IDs), 49 barrier occurrences (45 distinct MVT IDs).
  Road tags include paved/asphalt/gravel/other surfaces, track grades 1–5,
  smoothness, one-way and mode-specific access. Barrier tags include gate,
  lift_gate, swing_gate, block, locked=yes, opening hours and access.
  Counts include tile fragments and are not source OSM feature totals.
- Complete-way extraction includes nodes outside the requested rectangle;
  inferred archive bounds were much larger than the sample. Set explicit
  Planetiler bounds in the real-data launcher for future builds; that
  change is syntax-checked, not yet rebuilt or visually verified.
- The real-data map is a feasibility prototype, not a finished basemap.
  Peak memory/disk, automatic browser/network checks and actual Valhalla
  routing remain open. No HA OS deployment or full Finland map was tested.

### 2026-12-29 browser interaction and synthetic routing startup

- Maintainer confirmed the gate and dark-map toggles, zoom/pan and road
  and barrier clicks in the real Nuuksio preview.
- The pinned Valhalla image built two synthetic graph tiles successfully
  (10,240-byte tar). The experiment erroneously configured
  `serve_tiles=False`, so the container exited after the build instead
  of starting the API. Corrected the launcher and manual command to
  `serve_tiles=True`; live routing still requires a repeat run.

### 2026-12-29 successful synthetic routing rerun

Valhalla 3.9.3-266e7d5da responded to /status (HTTP 200) after building
and loading two graph tiles. All three route and edge-walk probes worked:

| Profile | Distance (km) | Estimated time (s) | Matched edge surfaces | Route latency (ms) |
| --- | ---: | ---: | --- | ---: |
| Baseline | 2.967 | 329.768 | 3 paved_smooth | 19 |
| Avoid unpaved | 2.967 | 329.768 | 3 paved_smooth | 2 |
| Adventure | 1.656 | 259.217 | 2 gravel | 1 |

All matched edges have use=road. Counts are not distance percentages.
The retained directory reported 137 MiB, mostly fixed database overhead;
the two graph tiles occupy a 10,240-byte tar. The missing traffic archive
warning did not prevent routing. These results validate one synthetic
preference contrast only; real-data, strict surface, access and unknown-tag
cases and representative performance remain unverified.

### 2026-12-29 real Nuuksio routing diagnostic

The real regional PBF produced five graph tiles (788,480-byte tar,
140 MiB retained directory). Service startup and /status succeeded,
but all three route requests returned HTTP 400. Both requested points
are on named asphalt roads in the local z16 MVT; route connectivity
inside the extract has not been established. The probe now prints the
engine's error code and bounded message; the launcher prints additional
container logs on failure. Retry with the same points before changing
costing or the extract. The container printed a hash of the input path
rather than the file content; independent content hashes distinguish
the two source PBFs. This is not a validated dataset version identifier.

The diagnostic rerun returned Valhalla 442 (No path could be found for
input) for every profile, with reverse search exhausted. Use the same-road
Nuuksiontie test described in section 4 next. A boundary-disconnected
network is a hypothesis, not a confirmed root cause.

### 2026-12-29 successful short real-data route

All three profiles returned 0.542 km, 59.348 s and five paved_smooth
road edges on Nuuksiontie. Route latency was 17/1/1 ms. The same small
regional graph therefore supports real-road routing and edge-walk traces
for this case. Next repeat the original longer route using the wider
regional extract in section 4. Real-world preference contrast remains
unverified.

### 2026-12-29 wider real-data routing result

The wider 23,491,635-byte PBF yielded eight graph tiles (42,506,240-byte
archive, about 3 s tile build, 241 MiB retained directory). All profiles
returned 14.635 km, 1,468.641 s and 143 paved_smooth road edges. Route
latencies were 24/3/3 ms. Enlarging the extract resolved the previous
442 for the original points. The builder reported 172 restrictions
exceeding max vias; their impact has not been established.

For the next mixed-surface probe, reuse the wider PBF and test
60.257226,24.581150 to 60.272199,24.562175. The first is on mapped
pavement near the Hankalahdentie junction, the second on mapped gravel
Hankalahdentie. These are public test points only, not a recommendation
for riding or a test of confirmed access rights. Record whether each
profile can route to the gravel destination; do not assume there is a
paved alternative or that an avoidance preference is a strict ban.

### 2026-12-29 real gravel destination result

All profiles returned 2.057 km, 463.125 s, one paved_smooth and six gravel
road edges. Route latencies: 27/2/1 ms. The result is consistent with the
[route API documentation](https://valhalla.github.io/valhalla/api/route/api-reference/)
allowing unpaved start/end sections under exclude_unpaved. It does not
establish strict paved/gravel-only or real-world preference contrast.

The public-only probe now reports matched OSM way IDs and limits location
correlation to a 50 m search cutoff. The launcher accepts multiple pairs
per graph. For the original synthetic PBF, test reversal, a destination
beyond the locked gate (node 7), the private way (node 10) and the prohibited
path (node 12):

```sh
bash experiments/route_planning/run_valhalla.sh /path/to/synthetic/sample.osm.pbf \
  60.290,24.575 60.290,24.545 \
  60.290,24.560 60.281,24.560 \
  60.290,24.545 60.283,24.545 \
  60.290,24.545 60.282,24.551
```

A no-path error is a valid observation in restricted cases, and the launcher
still exits nonzero after processing all pairs if any request failed. Check
matched way IDs against the fixture, and do not claim access compliance based
only on an unsuccessful route or a nearby snap.

### 2026-12-29 synthetic restriction batch results

| Case | Baseline / avoid-unpaved | Adventure |
| --- | --- | --- |
| Reverse | 2.967 km, way 102, paved_smooth | 1.656 km, way 101, gravel |
| Beyond locked gate | 442, no path | 442, no path |
| Private way destination | 0.848 km, way 105, paved_smooth | Same |
| Prohibited path | 171, no suitable edge | 171, no suitable edge |

Way 105 has access=private and no source surface tag. All profiles
returned two service_road edges with normalized paved_smooth. This is
not a known paved road or a permission grant, and the gate is at the
endpoint (not necessarily traversed). A version-matched source-tag
lookup and strict validation are required. These four observations do
not validate all access/one-way/turn restrictions.

Next run the live browser smoke checks on the already-built Nuuksio
PMTiles. The test now covers 390×844, 820×1180 and 1440×900, touch taps
on phone/tablet, mouse controls on desktop, no observed external requests,
page errors, and HTTP 206 archive responses. It is not a real-device test.
Use the project development environment per CONTRIBUTING.md:

```sh
uv run --locked python -m experiments.route_planning.browser_check
```

### 2026-12-29 browser test CSP diagnostic

The host launched Playwright, but wait_for_function evaluated a string
against the intentionally restrictive script-src policy. The smoke check
now uses locator assertions and Chromium layout metrics without enabling
unsafe-eval or bypassing CSP. The socket-free handler test asserts the
policy. Live browser verification remains pending; rerun the same command.

### 2026-12-29 browser viewport diagnosis

The old Nuuksio archive has inferred header center 60.1497246,24.63138
and no z12 center tile. The intended crop center 60.29,24.56 does have a
z12 tile containing 974 road features. The phone smoke test loaded the
map but saw zero roads at its initial center. The corrected Finnish
launcher already passes explicit bounds. Stop the old preview and rerun
`run_finland.sh` against the existing full Finland PBF (no redownload),
then run the browser smoke check. Do not relax the positive-road assertion.

The corrected archive header now matches the requested extent and center
(1,269,910 bytes, 945 addressed tiles). Mobile map readiness was 359 ms,
620 road and 8 barrier features. The smoke check reached its final network
assertion but treated a local `blob:http://127.0.0.1:8765/...` worker as
external. The classifier now recognizes only same-origin blobs, explicitly
counts them, and retains rejection of other origins. The actual CSP and
preview request guard are unchanged. Rerun the same browser command.

### 2026-12-29 successful live browser checks

| Viewport | Initial ready | Road features | Barrier features | HTTP 206 reads |
| --- | ---: | ---: | ---: | ---: |
| 390×844 (touch) | 453 ms | 620 | 8 | 7 |
| 820×1180 (touch) | 344 ms | 1,481 | 25 | 13 |
| 1440×900 (mouse) | 343 ms | 1,526 | 29 | 13 |

All passed gates, dark map, zoom, layout checks and network assertions.
Each reported one same-origin blob, zero external requests and zero page
errors. These are rendered features and emulated mobile viewports.

### Wider-region resource check

Use the previously generated 23.5 MB wider Nuuksio PBF. The launcher
uses the same pinned image digests, builds the map with explicit bounds,
then measures Valhalla build/startup and runs the existing route probe.
It leaves existing previews and source files unchanged, removes its own
containers and retains fresh public working directories.

```sh
bash experiments/route_planning/run_resource_check.sh /path/to/wider/sample.osm.pbf
```

Report sampled CPU/RAM (not exact peaks), Docker VM limits, allocated
working-directory KiB (including input, excluding Docker image/VM storage),
archive bytes, build time and observed elapsed time. Sampling may miss
short-lived peaks and is not an HA OS or full Finland benchmark.

### 2026-12-29 wider resource measurement and RP01 conclusion

ARM64 Docker Desktop VM: 6 vCPUs, 8,319,963,136 bytes RAM.
Input PBF 23,491,635 bytes. Observed resource samples:

| Metric | Planetiler | Valhalla |
| --- | ---: | ---: |
| Build stage time | 4 s | 3 s |
| Monitored build/ready elapsed | 5 s | 14 s |
| Max sampled memory | 868.7 MiB | 303.3 MiB |
| Max sampled CPU | 570.47% | 122.31% |
| Max sampled working directory | 52,700 KiB | 320,024 KiB |
| Final working directory | 52,700 KiB | 246,712 KiB |
| Archive bytes | 30,343,161 | 42,506,240 |
| Archive tiles | 13,621 addressed | 8 graph tiles |

Working directories include source and retained build files, not Docker
images/VM storage; the samples may miss short-lived peaks. Valhalla
service after route requests: 159.8 MiB RAM, 0.06% sampled CPU. All three
profiles repeated the 14.635 km route, with 25/3/3 ms route requests.
Verified the new PMTiles header has bounds 24.35,60.15,24.85,60.45 and
center 24.60,60.30. The nonfatal offline hostname and Valhalla restrictions/
traffic warnings remain recorded. The simplified regional map is not a
whole-country production benchmark.

RP01 regional feasibility is complete. Select MapLibre/Planetiler/PMTiles
and keep Valhalla for ordinary routing. Use the existing local app as the
initial shared public-map/graph storage and build target. Preliminary
upstream license and installed npm metadata review supports this direction;
production versions, notices and image transitive dependencies still need
review before distribution. The next phase is RP02, including whole-country
maps, HA OS compatibility, resource limits, update and backup/restore.
Strict surface and access routing remains an RP04 gate, not a feature
validated by this spike. No production code was changed by RP01.

## RP02.2 — Finland-wide map candidate

Use the full **public** Geofabrik Finland extract already downloaded for
RP01 (not the small `sample.osm.pbf`). Keep Docker Desktop running. The
new launcher needs a minimum of 20 GB free host storage as a conservative
experiment budget, not a measured requirement. Default container limits
are 4 CPUs and 6 GiB RAM (4 GiB JVM heap); the earlier 8.32 GB Docker VM
should accommodate them, but the country-scale build is not yet measured.

If the preview dependencies are not installed, run:

```sh
cd experiments/route_planning
npm ci --ignore-scripts --no-audit --no-fund
cd ../..
```

From the project directory, on the host terminal (adjust the public
source path if necessary):

```sh
uv run --locked python -m experiments.route_planning.run_country_map \
  "$HOME/trackatlas-rp01-finland.d5wZZu/finland.osm.pbf"
```

The script uses the published Planetiler 0.12.0 image by digest from the
[official container registry](https://github.com/onthegomap/planetiler/pkgs/container/planetiler),
not the RP01 SNAPSHOT. The build container has no networking and reads
the existing source via a read-only mount. No new OSM download is needed.
The candidate schema keeps the RP01 raw road, surface, access and barrier
tags. Country schema version 3 retains land/water and major roads from
zoom 4, secondary roads from z6, smaller through roads from z8,
residential/service roads and tracks from z10, and paths/barriers from z12.
The preview limits zoom-out to the archive minimum zoom. Version 3
adds OSM coastlines, place labels and named roads using system-local
fonts. Ocean fill, POIs and complete cartography remain future work.

Every invocation creates a new ~/trackatlas-rp02-* directory; it never
overwrites an earlier map. It samples Docker CPU/RAM and allocated cache
KiB while building. Samples are not exact peaks. Disk samples exclude
the existing source PBF and Docker images/VM storage. The container's
logs and resource samples are retained under map_cache. Build scratch
data also stays there. The launcher checks the source content hash before
and after generation, validates PMTiles v3 and road/barrier content by
decoding sample tiles near six public locations at zooms 4, 6, 8, 10, 12 and 16,
then renames the candidate to finland.pmtiles. The small map.json file
outside map_cache records source/schema/archive SHA-256, byte sizes,
generator image/version, available OSM replication metadata and inspection
results. A ready artifact requires both finland.pmtiles and map.json.
This is sampling, not an exhaustive tile or routing/access validation.
Failed runs retain diagnostic artifacts but do not publish a ready map.

After a successful build, use the printed directory (substitute its
actual suffix); the development-only loopback server is unchanged:

```sh
cd experiments/route_planning
npm start -- "$HOME/trackatlas-rp02-XXXXXX/map_cache/finland.pmtiles"
```

Stop any previous preview with Ctrl+C before starting another. The server
checks the selected file before listening and reports the absolute path
and byte size. If the browser reports HTTP 404 while reading the PMTiles
header, verify the server's archive path; rebuilding a validated map or
clearing the browser cache does not fix a wrong server-side path.

Open these local preview URLs:

- http://127.0.0.1:8765/#finland — country overview at the archive minimum zoom (z4 in schemas v2/v3).
- http://127.0.0.1:8765/#helsinki — urban roads.
- http://127.0.0.1:8765/#nuuksio — tracks, paths and gates.
- http://127.0.0.1:8765/#inari — northern coverage.

The fragments select fixed public test locations only; the preview does
not write viewed coordinates to the URL. In a separate terminal, from
the project root, run:

```sh
uv run --locked python -m experiments.route_planning.browser_check --country
```

This checks the three representative screen sizes at different public
locations, gate/dark/zoom controls, local range reads and absence of
external requests/page errors. On desktop it also zooms all the way
out to z4, checks roads at each level, visible water/land/place names at z4 and
a disabled zoom-out control at the minimum before zooming back in. Visually inspect surface colors, tracks,
paths and gates in each area. Report the build terminal output, the
contents of map.json and resources.log, and the browser check results.
Do not use private history in the preview. Neither this launcher nor the
development server is installed on HA OS yet.

### 2026-12-29 Finland build results

The maintainer's full-country build succeeded with Planetiler 0.12.0
and the version-1 country schema. The source was 782,241,041 bytes,
replication timestamp 2026-12-28T21:21:02Z (sequence 5015).

| Metric | Finland candidate |
| --- | ---: |
| Planetiler build | 156 s |
| Monitored elapsed | 161 s |
| Resource samples | 26 |
| Max sampled CPU | 406.91% |
| Max sampled memory | 4.75 GiB |
| Max sampled cache allocation | 4,452,932 KiB |
| Final cache allocation | 1,949,724 KiB |
| PMTiles bytes | 1,991,949,949 |
| Addressed tiles | 4,816,278 |

The independently rerun inspector passed all 18 location/zoom samples.
Sampled barrier occurrences: 9,483; not unique OSM IDs. Source, image/VM
storage and graph/update costs are not included in the cache allocation
samples. The retained artifact and map.json are available on the
maintainer's Mac. Run the Finland preview and country-mode browser
check next; no live Finland browser or HA OS claims yet.

### 2026-12-29 Finland browser evidence and zoom-out fix

The v1 country browser check passed at all three viewports, 480 ms
(Helsinki), 353 ms (Nuuksio), 337 ms (Inari). Each had zero external
requests/page errors. Manual zoom-out exposed the limited pyramid:
land/water absent below z8, no map below z6. Schema v2 now extends
overview to z4, adds road classes earlier, preserves raw attributes
and clamps the preview to the actual archive minimum zoom. Rerun the
same country builder and use the fresh path it prints before rerunning
the expanded country browser test. The existing v1 artifact is retained;
these changes are not yet validated against a live v2 build.

### 2026-12-29 country map context (schema v3)

The v2 map successfully built (2,046,814,065 bytes, 4,816,333
addressed tiles, z4–16, 168 s monitored, max sampled 4,608,184 KiB
cache allocation and 4.96 GiB RAM). All 36 inspection samples passed
in its manifest, including water and land at z4. The maintainer still
reported a sparse overview. It was not possible to confirm which
archive the running browser was serving from the restricted execution
environment. The preview now reports the actual schema version.

V3 adds OSM coastlines (line only, not ocean polygons) and named
city/town/village/hamlet/suburb points; style uses locally rendered
system glyphs, named streets at z14 and road-class line widths while
retaining surface colors. No external glyph service or new dataset.
Country inspection now requires coastline and named places at overview;
the browser check asserts v3, rendered place labels and the descending
zoom regression. Build and start the exact newly validated file with:

```sh
uv run --locked python -m experiments.route_planning.run_country_map \
  "$HOME/trackatlas-rp01-finland.d5wZZu/finland.osm.pbf" --preview
```

Open http://127.0.0.1:8765/#finland and check the status says Schema 3
(z4–16). V3 build and live browser rendering remain pending.

## RP02.3a — public Tervakoski–Riihimäki enrichment pilot

Start with regional evidence before changing the country map or routing
graph. Fixed public bounds (west, south, east, north): 24.40, 60.68,
24.91, 60.87. This includes Tervakoski, Riihimäki and nearby public
rural/forestry roads; it is not derived from private activity data.

The [Väylävirasto public OGC Features catalog](https://avoinapi.vaylapilvi.fi/vaylatiedot/ogc/features/v1/collections)
exposes these candidates:

| Collection | Purpose |
| --- | --- |
| digiroad:dr_paallystetty_tie | Surface code (arvo) |
| digiroad:dr_leveys | Carriageway width (raw arvo; documented cm) |
| digiroad:dr_kelirikko | Seasonal risk observations |
| tiestotiedot:paallysteiden_kunto | Pavement condition, provider status 2025-12-31 |
| tiestotiedot:soratieluokka | Gravel-road importance, not condition |
| tiestotiedot:sorateiden_kelirikko | Annual state gravel-road frost damage inventory |

The Digiroad API collections stopped updating on 2026-09-18; do not
identify this API snapshot as exactly Fintraffic's 2/2026 archive until
verified. Fintraffic's Digiroad distribution is CC BY 4.0, and the
[Väylävirasto WFS catalog](https://avoindata.suomi.fi/data/fi/apiset/vaylaviraston-avoin-wfs-rajapinta)
states CC BY 4.0 for that API. Verify exact OGC collection data licensing
and any exceptions before adoption; the pilot does not redistribute data.
Keep ODbL attribution and metadata for derived OSM records.

Run on the Mac terminal with Docker Desktop running. Reuse the current
public Finland extract; no need to redownload the 746 MiB PBF:

```sh
cd ~/Projects/TrackAtlas
uv run --locked python -m experiments.route_planning.run_enrichment_pilot \
  "$HOME/trackatlas-rp01-finland.d5wZZu/finland.osm.pbf"
```

If the downloads succeeded but a later stage failed, use the same Finland
PBF and the previous pilot directory (example from the initial host run):

```sh
uv run --locked python -m experiments.route_planning.run_enrichment_pilot \
  "$HOME/trackatlas-rp01-finland.d5wZZu/finland.osm.pbf" \
  --reuse-sources "$HOME/trackatlas-rp02-enrichment.lvvx8nt9"
```

This verifies the original OSM checksum, bounds, collection identities,
file sizes and source hashes before copying public downloads to a new
working directory. It does not query the OGC API again; missing layers
remain unavailable. It rebuilds the regional OSM extract and still needs
Docker and access to Debian packages. Original downloads and manifests
remain unchanged. Osmium 1.15 uses `--add-unique-id=type_id` for export.

The launcher fetches the six fixed regional public collections with bounded
pagination, then uses Osmium in a disposable Debian container to extract and
export public OSM road geometries. Downloads may fail individually; the
result explicitly records unavailable layers. No fallback to a different
provider occurs. The network queries are for this fixed public experiment,
never for a route or live viewed map. Geometry reconciliation is offline.

The OGC default response CRS is WGS84 longitude/latitude (CRS84).
GeoServer may identify this GeoJSON using a legacy EPSG:4326 name.
Recognized WGS84 names are accepted with valid longitude/latitude
geometry. The host response demonstrated that the provider can return
features just outside the requested rectangle. Preserve those features
in the downloaded collection rather than rejecting the entire layer;
the existing local reconciliation clips OSM lines to the exact pilot
rectangle and supplemental lines to its 5 m matching margin. Unexpected
CRS declarations, projected coordinates and clearly reversed Finnish
axes are still rejected, not silently converted. The source manifest
and terminal output count features with bbox overlap, outside the bbox
and without geometry; bbox overlap is not proof of actual line coverage.
The manifest records CRS declarations observed on collection pages.

All generated files go into a new `~/trackatlas-rp02-enrichment.XXXXXX`
directory. The public `map_cache/` contains the acquired GeoJSON and regional
PBF, plus `candidate.geojson` of matched fragments for local QA (e.g. QGIS).
`sources.json` contains source URLs, dates, hashes and errors; `report.json`
contains road-length and class coverage, raw source field profiles,
matches/partial/ambiguous/missing lengths, elapsed time and final disk usage.
Counts are based on clipped OSM line length, not unique road count or
national coverage. Return the terminal report or the two JSON manifests
for analysis; no need to upload the large public data files.

The conservative experiment uses a local metric approximation, 10 m
maximum fragments, 5 m matching distance and 25-degree alignment tolerance.
Continuous projected coverage is required; crossing, competing parallel
roads and partial coverage can be rejected. Reciprocal parallel-road check
samples endpoints/midpoint, so real-world accuracy still requires manual
validation. The retrieved 2026 API snapshot uses the newer Digiroad
surface codes (Fintraffic-hosted report 272 and report 278
confirm the newer scheme): 1/2/99 are grouped as paved, 3 as unpaved;
4 mixes materials and remains unknown, as do other codes. Code 99 means
known paved with unspecified material, not confirmed asphalt. The old
10/20/40 coding scheme is not applied to this snapshot. Conflicts
are reported separately and remain unknown in the candidate classification.
All raw OSM and supplemental properties remain in inputs; no access rule,
source PBF, PMTiles or Valhalla graph is rewritten. Raw condition codes
are not yet translated into a map palette; the default-off Road condition
layer is the next slice after source and matching validation.

Tests (no network or Docker needed):

```sh
uv run --locked pytest -q experiments/route_planning
uv run --locked ruff check experiments/route_planning/road_enrichment.py \
  experiments/route_planning/run_enrichment_pilot.py \
  experiments/route_planning/test_road_enrichment.py
```

Initial real retrieval, Docker execution, regional accuracy and resource
measurements are pending host execution. This is not a production pipeline.

### RP02.3a visual QA map (Tervakoski)

The host's completed pilot can now be visually compared against the local
schema-v3 Finland map. Use the existing successful pilot directory and
the matching PMTiles archive (both must have the same OSM source hash):

```sh
cd ~/Projects/TrackAtlas
uv run --locked python -m experiments.route_planning.preview_enrichment \
  "$HOME/trackatlas-rp02-enrichment.g1g6y3oo" \
  "$HOME/trackatlas-rp02-ru_kyety/map_cache/finland.pmtiles"
```

If the isolated node dependencies are missing, run `npm ci` in
`experiments/route_planning` first. The launcher verifies the local map
manifest/archive and supplemental checksums, recalculates the diagnostics
with the corrected surface code mapping, writes a new public QA cache
and starts the loopback-only server at **http://127.0.0.1:8766**. No
Docker or public API requests are required. The old pilot report, raw
downloads, map archive, routing graph and regular preview are unchanged.
Stop with Ctrl+C; generated files remain in the printed working directory.

The QA map offers these controls:

- **OSM only**: original road map (default).
- **OSM + Digiroad**: only newly classified segments recolored; dashed red
  marks unresolved surface conflicts. Track patterns stay independent.
- **Match quality**: green matched, amber partial, purple ambiguous,
  grey missing. A matched observation is not necessarily a known surface.
- **Raw Digiroad geometry**: optional dashed blue source geometry to check
  alignment and out-of-area observations.
- **Road condition**: independent default-off overlay, four published
  classes on successfully matched fragments. Snapshot date is not a
  measurement date. Missing condition is not interpreted as good.
- Click/tap a road to inspect OSM ID, original and candidate surface,
  match result, raw Digiroad code, matched width in metres, source IDs
  and dates where available. Overlapping results prompt closer zoom.
- Light/dark, gates and Fit pilot area are independent controls.

In a second terminal run the browser smoke check:

```sh
cd ~/Projects/TrackAtlas
uv run --locked python -m experiments.route_planning.browser_check --enrichment
```

Manually compare familiar streets and forestry roads; inspect unmatched,
partial, ambiguous and conflicting portions against the raw source,
then try the condition toggle and widths. The preview is English only,
consistent with the existing isolated prototype; not the final HA UI.
GeoJSON is deliberately regional, not a country-scale delivery format.
Do not install this server on HA OS or use private route/history data.

### RP02.3a nationwide enrichment feasibility

The nationwide candidate experiment reuses the same six public OGC
collections and source-code mapping as the Tervakoski pilot. It does not
use private locations or query the provider during route planning. The
first run is explicitly a three-region sample (Helsinki, Tervakoski area,
Inari), followed by an optional full grid run using the same work directory:

```sh
cd ~/Projects/TrackAtlas
uv run --locked python -m experiments.route_planning.run_country_enrichment \
  "$HOME/trackatlas-rp01-finland.d5wZZu/finland.osm.pbf" \
  --work "$HOME/trackatlas-rp02-finland-enrichment" --sample
```

Start Docker Desktop first. Once the sample result is reviewed, repeat
without `--sample` to process Finland. This can take hours, depending on
API throughput, density and host resources. No nationwide elapsed time or
storage estimate is validated yet. The initial local OSM highway export
uses Osmium with a 4 GB Docker limit and disk-backed node index. A SQLite
R-tree allows selecting a bounded region without repeatedly scanning the
national PBF. The index and source collections are checksummed; same PBF
and processing-code hashes are needed to resume. Ctrl+C is safe between
checkpoints; rerun the same command after interruption or an API error.
Completed regions and successfully downloaded collections are reused.
The script stops on insufficient free disk (<10 GB), download failures,
invalid geometry or checksum failures; dense regions are subdivided on
explicit capacity-limit exceptions. Do not retry repeatedly against a
provider throttle. No simultaneous requests are made; each page waits
0.5 s in addition to response time. If the provider objects to bulk API
use, stop and switch to a verified offline release instead.

Each leaf processes a local metric rectangle with a 0.001-degree query
halo, 10 m reciprocal OSM context and half-open east/north edge ownership.
Noneligible OSM ways remain in the ambiguity index. No-road grid cells are
skipped before source requests. Only matching fragments are emitted as
compressed, merged candidate GeoJSON, retaining source IDs and raw values.
Unmatched/rejected lengths remain in per-layer/road-class reports. The
reports aggregate length (rounded to metres per region), not source feature
counts, since features can overlap queries. Provider data across separate
queries is not an atomic publication; record retrieval dates and checksums.
All outputs are public-only and outside the repo. `sample-report.json` or
`country-report.json` summarizes coverage, bytes, elapsed time for the
current invocation and Python peak RSS; Docker is separately limited, not
measured as part of Python's RSS. The raw source files and SQLite working
index can be many times larger than the gzip candidates. Do not copy these
into HA's backed-up configuration or distribute them. The output is not
yet a browser-ready national overlay or production-ready PMTiles archive;
compact tiling and actual HA OS cache exclusion remain follow-up gates.

Fintraffic documents CC BY 4.0 Digiroad data and nationwide GeoPackage/
Shapefile release alternatives at https://www.fintraffic.fi/fi/digitaalisetpalvelut-4.
This experiment uses the existing confirmed OGC API rather than assuming
the separate release has identical content or schema. Exact licenses for
all additional Väylävirasto collections and ODbL distribution review remain
pending; no public redistribution of combined artifacts.

### Country borders (schema v5), map palette and viewport

The Road condition toggle paints matched condition segments thicker
(5 px at z10, 8 px at z14, 12 px at z17), independently of road styles.
The maintainer approved the provisional adventure-oriented palette: paved
motorways terracotta, paved main roads gold, paved minor roads light with
fine casing, all ordinary unpaved roads blue, unknown surfaces neutral,
five colored dashed track grades plus ungraded and dotted paths.
The warmer base, greener land and clearer blue water apply in both previews
with corresponding dark-theme colors. Desktop maps fill available window
height; mobile retains a scrollable legend below or beside the map.

Schema v4 omitted much of the eastern border because individual member
ways lack national tags. The source PBF contains Finland relation 54224
and its 241 boundary ways; 77 lack the individual admin_level=2 tag.
Schema v5 extracts the relation via Osmium and converts assembled rings
to real line geometry before Planetiler tiles it. This avoids artificial
tile-edge borders and retains the actual OSM administrative outline.
A strong violet line with a contrasting halo replaces the dashed style.
This is not a border-zone or access-restriction dataset.

The palette and height changes work with existing archives after refresh.
For the complete border, stop the old preview and rebuild from the same
PBF (no new Finland download):

```sh
cd ~/Projects/TrackAtlas
uv run --locked python -m experiments.route_planning.run_country_map \
  "$HOME/trackatlas-rp01-finland.d5wZZu/finland.osm.pbf" --preview
```

The builder requires line features at distributed border samples (including
Vaalimaa, Vartius and Raja-Jooseppi) before publishing v5. Older v3/v4
archives remain readable but their missing boundary geometry is not
repaired by the new style. Use the printed Ready path for enrichment QA.
The host build and live browser visual validation of v5 remain pending.
The national Digiroad enrichment process and checkpoints are unchanged.

If the initial sample stopped on `Unexpected coordinate reference system:
None` for gravel class, rerun the identical sample command after the
empty-CRS fix. The exact compatible pre-fix plan is upgraded automatically,
while the existing national index and successfully downloaded layers are
checksum-verified and reused. An empty complete collection with null CRS
is valid; nonempty null-CRS responses and incomplete downloads still fail.

### Optional KM10 terrain preview (Tervakoski)

Download public Maanmittauslaitos Korkeusmalli 10 m GeoTIFF sheets for
the entire pilot extent (24.40–24.91 E, 60.68–60.87 N) from the
[File service](https://asiointi.maanmittauslaitos.fi/karttapaikka/tiedostopalvelu).
Extract them into a dedicated public-data directory. Record the actual
delivery date for the CC BY 4.0 attribution. No API key is needed for
manual download; no keys are handled by this prototype.

```sh
cd ~/Projects/TrackAtlas
uv run --locked python -m experiments.route_planning.run_terrain_pilot \
  "$HOME/trackatlas-rp02-4ucal866/map_cache/finland.pmtiles" \
  "$HOME/trackatlas-km10/"*.tif \
  --delivered YYYY-MM-DD \
  --enrichment-cache "$HOME/trackatlas-rp02-qa.igbei_2m/map_cache"
```

Replace the example paths and date as necessary. Stop the old QA server
first if port 8766 is occupied. The process uses Docker GDAL in a bounded
disposable container, generates actual elevation lines and a source
manifest in a new public cache, and starts the combined preview on
http://127.0.0.1:8766/. Without --enrichment-cache it starts the simple
OSM + terrain preview on 8765; use the #tervakoski view.

The Contour lines toggle appears when a terrain cache is supplied.
Brown 50 m index contours appear at z9, intermediate 10 m contours at
z11, and 5 m detail at z13; index elevations are labeled from z11.
The terrain covers the pilot area only; country PMTiles are unchanged.
The manifest records dataset, actual delivery date, license and input
checksums. Use the same cache with `node serve.mjs ARCHIVE --enrichment
QA_CACHE --terrain TERRAIN_CACHE` to restart without rebuilding.

While the combined preview is running, run from a separate terminal:

```sh
uv run --locked python -m experiments.route_planning.browser_check --enrichment --terrain
```

Real KM10 generation and live browser rendering still require host-side
validation. The small regional GeoJSON is not the final national format.

### Nationwide KM10 contour package (CSC/Paituli 2019 snapshot)

For initial national visualization, use the public, versioned **2019**
KM10 snapshot from CSC/Paituli rather than requiring an MML API key.
This is not the latest monthly MML product. The source is from
[CSC Paituli](https://paituli.csc.fi/files), with the
[public data directory](https://www.nic.funet.fi/index/geodata/mml/dem10m/2019/)
and the published map-sheet index. Original MML dataset attribution,
snapshot year, retrieval date and CC BY 4.0 are retained. The official
MML API remains an option for a future current snapshot.

Prerequisites: Docker Desktop, Node prototype dependencies, uv, rsync
(macOS includes it). The initial public transfer uses the provider's
documented rsync service, which does not require credentials and is not
encrypted; the local hashes detect subsequent changes, not malicious
changes in the transport. If TCP 873 is blocked or the source is
unavailable, stop and report the error; never substitute an unknown
data source. This experimental build does not use or transmit any
private activity data.

Run from the repository root in another terminal. Do not stop or change
the nationwide Digiroad working directory.

```sh
uv run --locked python -m experiments.route_planning.run_country_terrain \
  --work "$HOME/trackatlas-rp02-finland-terrain"
```

Append `--download-only` if you want to acquire the data while leaving
the more intensive conversion and tiling until after Digiroad finishes.
Resume with the original command. Rsync reuses completed sheets and
partial downloads. The independent index is validated before contour
generation. Completed source, contour and PMTiles stages are SHA-256
verified before reuse; interruption within a contour generation or
tile-build stage restarts only that stage. Use a new dedicated work
directory if the recipe or input changes. The implementation uses 2 CPU
threads per build stage, 4 GB GDAL and 6 GB Planetiler memory limits, and
has a 20 GB minimum free-space check before each stage. The GDAL progress
callback also checks a 10 GB reserve. National peak storage and duration
remain to be measured; monitor free space, especially while Digiroad is
running. The source and GPKG are reproducible public-data artifacts,
not part of HA backups.

The build mosaics sheets lazily before contouring to avoid seams, generates
5 m elevation lines into a GeoPackage, then packages them using the
already-pinned Planetiler. Tiles contain 50 m contours at z9, 10 m at
z11 and 5 m at z13; maximum tile z14 (overzoom above that).
The decoder checks geographic samples, numeric elevations and layer
density before publishing `map_cache/contours.pmtiles` and
`map_cache/terrain.json`. The latter advertises nationwide coverage
only after successful publication.

Stop the ordinary preview running at 8765, then start with the local
base archive and completed terrain cache:

```sh
node experiments/route_planning/serve.mjs \
  "$HOME/trackatlas-rp02-4ucal866/map_cache/finland.pmtiles" \
  --terrain "$HOME/trackatlas-rp02-finland-terrain/map_cache"
```

Open http://127.0.0.1:8765/#tervakoski and zoom in. The independent
Contour lines checkbox and both map themes work with either the regional
GeoJSON or national PMTiles source. Only local range requests are used
when viewing the map. Add `--enrichment QA_CACHE` for the *regional*
Digiroad QA overlay at 8766; use the combined national preview below for the nationwide enrichment. While the normal terrain preview is running:

```sh
uv run --locked python -m experiments.route_planning.browser_check --country --terrain
```

Real acquisition, GDAL, Planetiler and live browser rendering require
host validation. Do not treat the current build as a production dataset
before those checks.

### Nationwide Digiroad PMTiles candidate (RP02.3a)

Package the completed nationwide enrichment run without another OSM export
or Digiroad service download. The existing source cache remains read-only.
Use a dedicated work directory outside the repository:

```sh
uv run --locked python -m experiments.route_planning.run_country_digiroad \
  "$HOME/trackatlas-rp02-finland-enrichment" \
  --work "$HOME/trackatlas-rp02-finland-digiroad"
```

Prerequisites: Docker Desktop running, the existing `uv` environment and
Node prototype dependencies (`npm ci` in this experiment if not already
installed). The source must have a successful `country-report.json`,
not just a sample. The script verifies every expected leaf report and
candidate gzip SHA-256, checks aggregate coverage, then creates a compact
compressed line sequence, a GDAL GeoPackage and separate Planetiler
vector archive. It preserves matched surface, width, condition,
seasonal restrictions, gravel class and frost inventory observations.
Unmatched data is never manufactured. Surface disagreements are explicitly
marked as conflicts; unknown condition is represented by 0, not good
condition. Seasonal codes are raw inventory values, not real-time
restriction or access decisions. Raw source records stay in the original
enrichment cache.

Only matched fragments are packaged, never the entire base map or
elevation layer. Main road attributes appear at z10, other roads at z12,
maximum native z14 (overzoom above this). The tiles contain OSM way
identifiers, surface reconciliation status, matched source names and
compact descriptive attributes, not duplicate full source records.

The pipeline limits GDAL to 4 GB and Planetiler to 6 GB RAM, two CPUs
each, requires at least 10 GB free before stages and checks free space
during sequence preparation. Actual peak scratch storage is not yet
measured; leave additional space. Repeat the command to reuse verified
completed stages after an interruption. If input or recipe changes, use
a separate work directory. Final artifacts:

- `map_cache/digiroad.pmtiles` — optional nationwide road overlay.
- `map_cache/digiroad.json` — checksum, matching OSM snapshot, source
  retrieval ranges, counts, attribution and tile inspection report.
- `package-plan.json` — local provenance, including all leaf report hashes.

Only the archive and compact manifest are intended for eventual
distribution, after source licensing/accuracy review; intermediate files
and raw sources remain reproducible build cache. A future module manager
must compare the OSM snapshot with the installed base map and verify
checksums before enabling the layer. The national overlay is now available in the combined preview below.
The regional QA preview and existing terrain layer remain available independently.
The decoder is executed before publishing the archive; no routing changes
are made.

**GDAL 3.6 compatibility:** if the original command failed with
`Unknown option name '-if'`, repeat the same command after updating
the code. The exact previous recipe migrates automatically after
validating the existing compressed sequence checksum. The corrected
converter uses GDAL's Python API and first runs a small gzip sequence
smoke test. No regenerated sequence or new downloads are needed.

### Combined Finland preview (OSM + Digiroad + KM10)

After the national packaging finishes, stop any old preview listening on
8765 (Ctrl+C in its terminal) and run:

```sh
node experiments/route_planning/serve.mjs \
  "$HOME/trackatlas-rp02-4ucal866/map_cache/finland.pmtiles" \
  --digiroad "$HOME/trackatlas-rp02-finland-digiroad/map_cache" \
  --terrain "$HOME/trackatlas-rp02-finland-terrain/map_cache"
```

Open http://127.0.0.1:8765/#tervakoski. The server verifies both road
archives against their manifests and rejects OSM snapshot mismatches.
Digiroad surfaces and contour lines start enabled; road condition and
Digiroad coverage start disabled. Surface additions use existing road colors; conflicts are
dashed red/pink and existing track grade colors remain independent.
Enable Digiroad coverage to highlight matched surface observations,
including unchanged OSM surfaces and conflicts. Teal indicates paved,
violet indicates unpaved and amber indicates an unclear source surface.
Unhighlighted roads lack a matched surface observation in the displayed
tiles; they do not necessarily lack data in the original Digiroad source.
Coverage uses the existing archive (no additional download), with major
roads from z10 and minor roads from z12. Disable condition and surface
overlays for an unobstructed coverage comparison.
Condition data is conspicuously wider than ordinary roads, and only
valid matched classes 1–5 are drawn. At z8–10 the server derives
viewport-sized condition tiles from existing z10 data, retaining the actual
line geometry and classes; individual source detail is available from z10.
Gates/barriers have outlined pictograms (gate, lift/swing gate and
bollard/block) and are visible from z8. At z8–12, a local overview derived
from the z12 barrier points groups nearby symbols with a count; click a
group to zoom in. No barrier state or actual closure is inferred.
The overview requests are handled by the preview server, so restart it
after installing these changes. Neither PMTiles archive is rebuilt. Click a road's matched fragment to
inspect available source attributes. Switch off all three Digiroad controls
to return to the original OSM representation and popup attributes.

Run in another terminal while the server is listening:

```sh
uv run --locked python -m experiments.route_planning.browser_check \
  --country --digiroad --terrain
```

The three final PMTiles artifacts occupy 4,445,421,227 bytes (~4.45 GB);
the base and Digiroad alone occupy ~2.67 GB. Raw sources and staging
artifacts are not shipping packages. Preview rendering is still a local
candidate test, not production installation.
