# TrackAtlas — route planning and exploration plan

**Status:** Product direction agreed on 2026-12-29; RP01 regional feasibility
complete, RP02 production validation pending. This is a staged plan, not a release promise.
Adjust it as development and real-world feedback reveal better solutions.

## 1. Vision and scope

Make TrackAtlas a single local-first application for viewing past activities,
planning future journeys and exploring unfamiliar roads. The motivation is
to avoid switching between a route planner (such as Stegra) and a separate
activity history map. Use existing planners as usability references, not as
UI designs or assets to reproduce.

Motorcycling and gravel exploration are important initial use cases, but
routing must support different travel modes independently of the user's
activity categories and equipment. Keep existing import, history, heatmap
and statistics functionality intact. Follow [SPECIFICATION.md](SPECIFICATION.md),
[SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md) and
[UI_GUIDELINES.md](UI_GUIDELINES.md). This plan does not expand the historical
0.1.0 MVP or alter its security/release gates.

The first useful planner must combine manual route editing, independently
selectable routing modes for each leg, free drawing, a locally styled map,
toggleable gates and passive activity history.
Automatic discovery and round-trip optimization follow later.

### Geographic product scope (maintainer decision 2026-12-30)

The Route Planner is a **Finland-only product feature**. Develop, deliver,
maintain and validate the detailed local planner basemap, surface and
condition enrichment, gates/barriers, terrain/elevation, roadworks, local
place/address search and automatic route planning for Finland only.
This is the supported scope, not a commitment to expand later. Do not spend
current development time acquiring, licensing or normalizing equivalent
foreign datasets, and do not assume that unavailable or paid datasets have
acceptable quality or redistribution terms.

Keep the existing optional Valhalla app's Finland, Sweden, Norway and
Estonia country selection and historical GPX road-matching workflow
unchanged. That capability does not imply planner coverage in those
countries. Import, storage, viewing, statistics and export of recorded
activities remain geography-independent. If a planning request exceeds
verified Finland coverage, communicate that limitation rather than silently
using a foreign routing graph, implying equivalent coverage or downloading
more public data. Preserve existing activity data and saved routes.

Continue to identify public packages by geographic coverage, source and
purpose, without hard-wiring Finland-specific assumptions into generic
storage or data contracts. Reconsider additional planner countries only
after an explicit product decision and independent data, licensing,
maintenance, quality and hardware evaluation.


Future standalone macOS and Windows editions are part of the approved
long-term direction. Keep map generation, styling, routing contracts,
planner state and public asset storage reusable across hosts where practical.
Home Assistant remains the current deployment target; do not add desktop
packaging or licensing to RP02. See
[desktop architecture](ARCHITECTURE.md#13-future-desktop-editions-and-licensing).

## 2. Local OSM vector map

### Required behavior

- Use local OpenStreetMap-derived vector data with a TrackAtlas-controlled
  style. Support light/dark themes, legibility at useful zoom levels and
  normal pan/zoom behavior on desktop and mobile.
- Distinguish known asphalt/paved roads, gravel roads, forestry/agricultural
  tracks, paths and unknown surfaces. Use line colors, widths and patterns
  with a legend; do not rely on color alone. Distinguish better and worse
  tracks where information supports it.
- Treat surface, road purpose, condition and access as independent
  attributes. For example, a forestry track may be paved and an ordinary
  public road may be gravel. Do not equate every unpaved road with gravel.
  For map readability, group known gravel and other recognized unpaved
  surfaces into one visual color and legend category (Gravel / unpaved),
  while preserving original tags for details and routing. The original
  equal-width rule is superseded by the approved 2027-01-02 road-style
  refinement below. The maintainer previously approved a prototype palette: ordinary known
  unpaved roads share blue, paved motorways are terracotta, paved main roads
  gold and paved minor roads light with a fine casing. Ordinary unknown
  surfaces remain neutral. For tracks, the five explicit OSM track grades
  use distinct dashed colors (teal, green, ochre, rust, red), ungraded
  tracks neutral and paths dotted. This is a cartographic change only;
  firmness is not current condition or access, and raw surface remains
  available for inspection and routing. Iterate on the style after QA.
  For Finnish localization use a neutral common label (proposed: Soratie /
  päällystämätön); retain original surface in road details.
  Add Finland-specific public road attributes in RP02.3a, subject to the
  evidence gates below. Retain source provenance and unknown values;
  never treat an inferred surface as confirmed or silently relax routing
  constraints.
- Preserve the useful OSM attributes in the selected tile schema: highway,
  surface, tracktype, smoothness, access and relevant mode-specific access,
  plus barrier and available barrier restrictions. Keep sufficient geometry
  detail for close-up route editing. Missing values remain unknown; if
  inferred data is introduced later, distinguish it from recorded tags.
- Provide independent layer toggles for gates/barriers and private history.
  A shared toggle for gates and barriers is sufficient initially; optional
  subtype controls can follow. Show mapped `barrier=gate`, `lift_gate` and
  `swing_gate`; other relevant barriers (bollards, blocks) may be included
  with distinct symbols. Show mapped access, locked status and opening hours
  when available, without inferring actual current conditions.
- Provide a regional overview for planning direction before editing a
  specific route: visible high-contrast barrier symbols and count-based
  clustering at wider scales, and the pavement-condition overlay at
  regional zoom levels. Avoid silent disappearance of these layers at
  ordinary planning scales. The current preview targets z8 and above;
  validate visual clarity, responsiveness and accessible differentiation
  on mobile and desktop. Preserve unknown/missing observations and
  avoid representing mapped barriers as confirmed live closures.
- Support local base map mode even without Internet access after assets and
  data are installed. Retain the neutral/local grid and existing explicitly
  authorized external basemap as fallbacks for history browsing; never
  silently switch to an external provider when local maps fail.
- Show a clear legend, map coverage and unavailable/outdated data status.
  Apply the relevant OSM attribution and distribution obligations.

### Proposed implementation and feasibility gate

The current app renders activity geometry using its Canvas renderer and has
a local Valhalla app for matching recorded GPS traces. Do not assume the
earlier MapLibre feasibility experiment constitutes a production renderer.

Use the same regional public OSM snapshot as input to two separate products:

```text
Geofabrik regional .osm.pbf (public OSM data)
  -> vector tile build -> local tile archive / service -> map renderer
  -> Valhalla graph build -> local routing / matching API -> TrackAtlas backend

Encrypted TrackAtlas vault -> authorized private overlay / planner API
                           -> activity history / planned route editor
```

The validated RP01 direction uses **MapLibre GL JS** for the map renderer,
**Planetiler** with a custom profile for public vector tiles, and **PMTiles**
for a locally served read-only archive. Production dependency versions and
packaging are still subject to validation. A ready-made general
basemap can be a useful prototype but is not sufficient if it omits
surface, track or barrier information. Reuse public source files instead
of downloading them twice where practical.

RP01 selected MapLibre GL JS, Planetiler and PMTiles for the initial
production map direction, and the existing Valhalla engine for ordinary
routing, subject to the RP02/RP04 acceptance gates. Prefer extending the
existing local Valhalla app for public data management, a shared OSM source
and an excluded cache; serve map ranges through a local service and the
authorized HA integration rather than exposing the backend directly to
browsers. Build public artifacts in a dedicated background process outside
HA Core; do not require Docker socket access or privileged containers.
Retain an option to supply locally built public artifacts if resource
constraints prevent a host-side build. Exact service packaging, stable
Planetiler version and HA compatibility must be verified in RP02.
Verify supported HA deployment, local authenticated access where
needed, range requests, resource limits, tile attribution, dependency
licenses and all styles/font/sprite assets. No heavy tile build on the HA
event loop. Keep map generation optional for installations that only need
the activity library.

Start with a small Finnish extract for quick iteration, then validate the
whole country, including urban and rural areas. The planner is limited to
verified Finland coverage; existing multi-country historical matching
remains independent. Associate tiles and routing
graphs with their source snapshot and schema/build versions. Publish
completed artifacts atomically, retain the previous usable version until
the replacement is verified, and provide cleanup of obsolete public data.
Do not discard private records or silently recalculate saved routes on map
updates.

### RP02.3a — Finnish public road attributes and condition

The maintainer approved using Digiroad and public road-condition data on
2026-12-29. Keep OSM as the network/base-map foundation; enrichment is
optional by region and must not require a live third-party service.

| Source | Intended information | Limitations to verify |
| --- | --- | --- |
| Fintraffic Digiroad 2/2026 | Surface, carriageway width, functional class, recurring frost damage (kelirikko) and seasonal restrictions where available | State-road surface snapshot is from May 2025; private-road coverage and field semantics need inspection |
| Väylävirasto Päällysteiden kunto | Published pavement-condition classes at 100 m road intervals | Paved-road condition only; establish actual coverage, measurement date, vector download/access and license before adoption |
| Väylävirasto Soratieluokka | Importance class of gravel roads | Not measured surface condition, width or a rideability guarantee |
| OSM smoothness and tracktype | Recorded physical usability and track characteristics | Sparse/unknown values stay unknown; tracktype is not a current-condition measurement |

Use [Fintraffic's data instructions](https://www.fintraffic.fi/fi/digitaalisetpalvelut-4)
and [release notes](https://www.fintraffic.fi/fi/digitaalisetpalvelut-17)
for Digiroad retrieval and provenance. The published Digiroad data is
CC BY 4.0; the old service ended in September 2026 and the successor
Digitraffic Road Network is planned to publish data in spring 2027.
Confirm the separate Väylävirasto datasets' exact licenses, metadata and
any distribution requirements; record attribution and modifications.
Review ODbL obligations for any public distribution of merged data or
products, independently of the TrackAtlas software license. Do not
upload anything to OSM or publish enriched artifacts as part of this task.

Start with a public regional pilot in Kanta-Häme, covering the
Tervakoski–Riihimäki area and surrounding road network. Include urban,
rural and forestry roads. Download only necessary public layers, inspect schema/CRS and source dates, and choose
simple, reproducible spatial reconciliation. Require direction, distance
and segment-overlap checks; parallel roads, ramps, crossings and partial
matches must not transfer attributes to the wrong road. Split or preserve
partial-segment coverage where a condition class changes; never extend a
100 m observation along an entire OSM way. Compare existing and enriched
coverage by road length and road class, report conflicts, ambiguous matches
and actual storage/build costs. Keep missing or ambiguous values unknown.

Preserve original OSM and supplemental values with source, release and
observation date (when available). Derive display categories only from
validated mappings; do not silently overwrite conflicting information or
infer condition from road material, width, importance or legal access.
Keep measured pavement condition, OSM usability and seasonal risk distinct.
State clearly that observations are not live road conditions. Never infer a
permission to drive or bypass known restrictions from an enrichment.

The first map deliverable is an independent, default-off **Road condition**
layer with accessible legend in both themes and details showing source and
observation date (or unknown). Keep surface colors and history/gates toggles
unchanged when off. Use the published four pavement classes plus unknown;
do not combine incomparable gravel/OSM classifications into one score.
Show OSM usability and seasonal risk separately where supported, with no
assumed gravel condition where measurements are absent. Optional seasonal
and width layers can follow once validated. Condition-aware routing is a
later RP04 experiment, not an automatic change to current Valhalla profiles.

Place downloaded public datasets, generated artifacts and working files
under the excluded public map cache, not the encrypted vault or repository.
Keep small source/version/checksum/attribution manifests outside the cache.
No location-based external queries during planning, no private tracks in
builds, no plaintext user observations. Preserve the existing validated
OSM-only map if enrichment is absent or fails, with explicit status and no
external fallback. Measure the impact on the existing disk budget.

Exit gate: regional evidence of source retrieval and licenses, measured
coverage and accuracy, validation of segment mapping (including synthetic
parallel-road/crossing/partial/conflict/missing cases), local light/dark
layer behavior and resource use. Then decide how to scale to Finland and
include in the authenticated delivery/update workflow. The previously
planned RP02.3 authenticated tile delivery is retained as RP02.3b; do not
skip the production privacy, backup/restore or rollout gates.

### Optional roadworks and traffic restrictions (RP03–RP04 follow-up)

The maintainer requested a roadworks layer on 2026-12-29. Use Fintraffic
[Digitraffic road traffic messages](https://www.digitraffic.fi/tieliikenne/)
(CC BY 4.0, [terms](https://www.digitraffic.fi/kayttoehdot/)) as the
first candidate. The documented simple GeoJSON endpoint
`https://tie.digitraffic.fi/api/traffic-message/v2/roadworks` is preferable
to parsing DATEX II XML initially. Verify actual schema, geometry coverage,
validity times and service limits before adoption. Consider separately
published traffic announcements and temporary weight restrictions later.

Unlike static road attributes, roadworks are time-dependent: fetch a public
nationwide feed on the local backend at a provider-compliant interval,
only after explicit owner opt-in for network access. No per-route,
viewport, coordinate or history queries to the provider. No personal
identifiers in request headers; disclose that the provider sees the host IP.
Cache only public notices and required location geometries in the excluded
map cache; do not rebuild PMTiles or the routing graph for each update.
Bound network timeouts, response size, parsing and retry frequency; use
validated fixed endpoints and render notice text safely. Keep this optional
and independent of local map and route planning availability.

- Default-off **Roadworks** toggle; highlight affected road sections where
  trustworthy line geometry is supplied or validated, otherwise show the
  reported point/area without suggesting exact road coverage.
- Show description, reported impacts, validity period, source and most
  recent successful refresh. Distinguish active, future and expired work;
  use the user's local time to display UTC source timestamps. Show stale,
  unavailable and uncertain status explicitly; never imply no roadworks
  when the feed is missing or incomplete.
- After route editing exists, check intersections with planned routes
  locally and warn about relevant work/closures at the planned travel
  time when known. Do not silently reroute or alter saved routes. Add
  avoidance of confirmed, applicable closures in RP04 only after geometry,
  time/direction and Valhalla behavior validation; ambiguous notices are
  warnings, not invented closures. Do not claim real-time completeness.
- Test opt-in/offline behavior, fixed public requests, freshness/expiry,
  schedule and timezone conversion, malformed/oversize responses, missing
  geometry, ambiguous intersections, layer independence and route warnings.
  Keep user route geometry and preferences private and subject to normal
  vault locking/authorization requirements.

This is a later slice, not a prerequisite for the static RP02.3a pilot or
basic point-and-click planner. No external traffic feed is enabled yet.

### Approved map and routing follow-ups (2026-12-31)

The detailed source and acceptance requirements are recorded in
[DECISIONS.md](DECISIONS.md#rp02rp03rp04--surface-defaults-finnish-barriers-hillshade-and-avoidances).
For RP02, automatically use reliable matched Digiroad surface attributes
with OSM fallback, preserve unknowns/conflicts/provenance, and keep
coverage as a diagnostic rather than a normal layer control. Pilot MML
road-barrier and gate points as complementary OSM map data, and optional
local MML raster hillshade with a default-on visibility switch when
installed. The separate MML orthophoto experiment was completed and
rejected on 2027-01-01 due to storage requirements; aerial imagery is
not part of TrackAtlas scope. See DECISIONS.md for measured evidence.
These are separate follow-ups, not prerequisites for the
inventory layout or grounds to bypass existing HAOS acceptance gates. The
regional MML barrier experiment now has an offline candidate builder and
explicit development preview mode; see
[RP02 barrier pilot](../experiments/route_planning/README.md#rp02-follow-up-regional-mml-barrier-association-pilot).
Real KMTK exports for the Tervakoski/Riihimäki rectangle have been
processed locally; the detailed OSM export preserves feature IDs and
reduces tile quantization. Source completeness, real association precision,
coverage and render validation are still required. Do not adopt a
production package or derive route exclusions from this candidate. The next independent hillshade pilot now has an
explicit offline regional conversion recipe and optional preview layer; see
[RP02 hillshade pilot](../experiments/route_planning/README.md#rp02-follow-up-regional-mml-hillshade-pilot).
Both real regional 8/32 m raster candidates passed archive validation and
rendered successfully. The maintainer selected 32 m after the visual
comparison and reported dark-theme/mobile acceptance. A separate bounded
national 32 m development candidate has been built (240,349,381 bytes)
and visually accepted by the maintainer. The independent
`finland.hillshade` package now supports verified local lifecycle and
signed-catalog compatibility (`map-catalog-v2` and `hillshade-png-v1`),
authenticated generation-pinned PNG PMTiles ranges, and the accepted
default-on raster style below contours and roads. Older integration
versions receive only the original six package rows. Real HAOS resource
costs, installation and rendering, and public distribution approval
remain pending. The standalone
preview also restores the approved automatic KM10 elevation colors using
the separate relief package. The regional orthophoto pilot was visually
evaluated at all four resolutions. No production aerial map, regional
aerial package, compression comparison or download functionality will
be implemented.

For RP03–RP04, plan routing preference controls for highways, tolls,
ferries/lossis, unpaved roads, poor condition, gates and private roads.
Distinguish a preference from a strict exclusion; verify returned route
edges for strict exclusions and report failure/uncertainty explicitly.
Evaluate pinned Valhalla support by profile; map overlays alone do not
alter routing. No new sources or capabilities are implemented by this
planning amendment.

### Optional terrain and independent map layers (follow-up)

The maintainer approved a topographic presentation and independent layer
controls on 2026-12-29. Terrain information should benefit cyclists, hikers
and other activities as well as motorcyclists. Keep a distinct TrackAtlas
style rather than reproducing another application's cartography.

- Evaluate the National Land Survey of Finland (Maanmittauslaitos)
  [10 m elevation model](https://www.maanmittauslaitos.fi/kartat-ja-paikkatieto/aineistot-ja-rajapinnat/tuotekuvaukset/korkeusmalli-10-m)
  as a common source for contours and later elevation analysis. Compare
  existing public vector contours where useful. Verify source terms,
  attribution, resolution, vertical datum and coverage before distribution.
- Pilot terrain around Tervakoski and a more hilly Finnish region. Use
  thin muted brown contours, stronger labeled index contours and
  zoom-dependent density (for example 50 m overview and 5–10 m detail,
  subject to visual validation). Keep roads, active routes, historical
  tracks and symbols legible in both themes. Improve land-cover contrast
  without copying the reference map.
- Prefer an optional, separately versioned local PMTiles contour archive;
  evaluate hillshade and reusable local elevation samples separately.
  Keep all downloaded or reproducible public terrain artifacts outside
  HA backups under the existing public-cache rules. Measure disk, build
  and rendering costs before adopting nationwide terrain packaging.
- Provide one accessible Map layers control with independent visibility
  switches: Previously ridden tracks, Gates and barriers, Road condition,
  Roadworks, Contour lines, Terrain shading and Points of interest.
  Only expose implemented layers; indicate missing/stale datasets clearly.
  Preserve existing defaults (notably default-off Roadworks and
  Road condition); agree on new layer defaults during visual QA.
  Layer visibility alone must not change routing, waypoints or filters.
  Private history remains passive and unlocked-owner-only.
- Later, evaluate route elevation profiles, cumulative ascent/descent
  and gradient estimates from local samples. Terrain elevation is not
  necessarily road elevation on bridges or in tunnels. Report missing
  and uncertain values, and validate sampling and smoothing before
  presenting ascent or adding optional climb-aware cycling routing.

The maintainer approved a small independent KM10 prototype during the
RP02.3a national run. It uses manually acquired public GeoTIFFs, disposable
GDAL tooling and bounded regional GeoJSON (50/10/5 m zoom-dependent detail).
No new application runtime service or prerequisite is introduced. Actual
source generation and visual validation are pending; nationwide packaging
remains a separate follow-up.

### Storage budget

See [HAOS hardware planning profiles](HARDWARE_REQUIREMENTS.md) for
provisional host requirements and the reference benchmark matrix.

The maintainer accepts a planning budget of **20 GB free disk space** for
Finland map/routing data and generation/update overhead. This is not a hard
requirement or a measured peak; verify and revise it during the spike.

| Component | Finland planning estimate |
| --- | ---: |
| Public OSM PBF | ~0.75 GB |
| Valhalla graph | ~1 GB |
| Custom vector tiles | 1.5–3 GB |
| Other map resources and overhead | Additional allowance |
| Installed map and routing data | ~3–6 GB |
| Local build/update working space | 15–20 GB recommended |

Exclude private activity storage, backups, container images and the rest of
the HA installation from these estimates. Duplicate retained country
graphs, temporary tile directories and atomic updates may increase usage.
Measure actual peak disk, RAM, CPU, build duration, startup time and map
latency on representative HA hardware before settling operational limits.
Support progress and useful errors for insufficient resources and permit
building public map artifacts elsewhere if the HA host is too limited.

RP01 measured a wider public regional PBF of 23.49 MB: a 30.34 MB map
archive and 42.51 MB routing graph archive. Sampled build memory reached
868.7 MiB (Planetiler) and 303.3 MiB (Valhalla); sampled Valhalla service
memory was 159.8 MiB after routing. These results establish regional
feasibility on the ARM64 Mac Docker VM, not whole-country resource limits.
Keep the Finland planning budget until RP02 country-scale and update tests.

Reference sizes discussed on 2026-12-29: Geofabrik Finland PBF (~746 MB)
and Shortbread vector package (~1.7 GB); a third-party Finland Valhalla
graph (~972 MB). These are comparison data, not TrackAtlas build results.
Planetiler recommends working SSD space of roughly 1 GB plus 5–10 times
source PBF size.

### Modular public map packages

Maintainer approved user-selectable downloads on 2026-12-30. A map
installation must not require every available dataset. Separate installed
packages from map-layer visibility: hiding an installed layer does not
remove it, and displaying a missing layer must not trigger an automatic
download. The neutral local canvas and private activity library remain
usable without any downloaded map package.

Organize public assets by geographic coverage and purpose. Finland is the
only supported planner delivery target; smaller Finnish regional downloads
may be evaluated later. Existing multi-country matching graph selections
remain supported separately.

| Package | Initial policy |
| --- | --- |
| Local OSM basemap | Required only for detailed local planner map display; Finland |
| Valhalla routing graph | Optional, required for automatic Finland planner routing; existing Finland/Sweden/Norway/Estonia selection retained for historical matching |
| Digiroad enrichment | Optional Finland supplement for road attributes and conditions |
| Terrain contours | Optional, not installed by default |
| Future offline address search/elevation model | Separate optional candidates, subject to validation |

A package may provide multiple visible layers. Do not duplicate its
download for different views or create a separate archive for every
checkbox. Enrichment must declare the compatible basemap/source snapshot;
route matching must check map/graph compatibility where applicable.
Disabling or removing a package must not delete user routes, originals,
metadata or previously recorded measurements. Report unavailable
functionality explicitly, retain manual route geometry, and never silently
switch to an external provider.

- Show download size, installed size, required free space (including
  staging and rollback), coverage, source, version and freshness before
  acquisition. If sizes are unknown, identify estimates as such.
- **Mandatory release invariant (RP02-A01):** integration/HACS and companion
  app software updates, reloads and restarts must not download any public
  map artifact bytes, rebuild, delete or replace an installed package
  solely due to a software version change. Keep compatible packages
  installed and usable offline. Software versions do not select data
  versions or invalidate the package cache.
- Keep package checking, installation, update and removal independent of
  normal software updates. Automatic package updates are off by default;
  any future opt-in scheduler must remain independent of software releases.
  Show per-package version, freshness, size and availability and allow
  users to update only the packages they select. If a basemap/source
  update requires another package, explain the dependency and total
  download before obtaining explicit authorization. If no compatible
  installed package can be used after a software update, retain its bytes
  and report the incompatible functionality; never silently fetch a
  replacement. Prefer backward-compatible readers and local metadata
  migrations over data replacement.
- Explicit owner-controlled installation, updates, cancellation and removal;
  explain dependencies and consequences, and verify authoritative local
  package state on the backend. No download of unselected optional modules.
- Verify trusted package metadata, checksums and compatible schema/source
  versions before publishing; stage atomically with bounded disk use and
  preserve the last working package on failure. Protect against path
  traversal, untrusted manifests and arbitrary remote URLs.
- Prefer building large reproducible public artifacts outside HAOS and
  distributing validated ready-to-use packages, subject to source licensing,
  hosting and integrity review. The distribution mechanism is not selected;
  allow a verified locally supplied package without requiring cloud accounts.
- Apply the public-cache backup/restore rules below. Store only selection
  and small recovery metadata in backed-up settings; no private data in
  the excluded cache. Restore missing packages only with authorized network
  access or a verified local artifact.
- Share package identity, manifest and lifecycle semantics between future
  desktop and HA deployments without introducing desktop dependencies now.

Current measurements: OSM Finland PMTiles approximately 2.1 GB and the
5 m contour PMTiles 1.775 GB; national Digiroad package and routing graph
sizes remain unverified. Raw KM10, intermediate GeoPackage and enrichment
working data are build artifacts, not installation requirements. Benchmark
10/20 m contour variants and suitable simplification against the 5 m
baseline, targeting a compact optional package (aspirational <500 MB)
without silently lowering the quality of an installed package. The 20 GB
free-space planning budget must be revisited with measured installed,
download and update peaks; do not make a fixed storage guarantee yet.

Acceptance before production distribution: RP02-A01 and RP02-A02 in
[ACCEPTANCE.md](ACCEPTANCE.md) are blocking. Test base-only and no-map
configurations, optional package installation/removal, dependency/version
mismatch, insufficient space, interrupted/corrupt downloads, rollback,
offline operation, unchanged private data, and actual HAOS backup/restore. Verify the software-update and independent
package-update scenarios in [TESTING.md](TESTING.md#haos-software-updates-and-public-map-package-lifecycle).
Measure installed and peak update storage on representative HA hardware.
No production package manager or distribution service is implemented yet.

### RP02.4 — Independent map package management

Accepted by the maintainer after RP02.3b. Keep the existing Finland map
packages and their cache directories intact, and finish RP02 before
production acceptance. Implement and validate in small slices:

| Slice | Deliverable |
| --- | --- |
| RP02.4.1 | Read-only installed package inventory, stable identities, size, compatibility and available disk space. |
| RP02.4.2 | Administration UI for package inventory and explicit locally supplied package install/update/remove; show sizes, dependencies and authorization before changes. |
| RP02.4.3 | Trusted release catalog and explicit, resumable downloads of selected packages; evaluate distribution, licensing and integrity before enabling network acquisition. |
| RP02.4.4 | Complete atomic publication, interrupted-operation recovery and rollback, independent lifecycle for routing graphs, and persisted selections/recovery metadata. |
| RP02.4.5 | Real HAOS online/offline upgrade, backup/restore, performance and failure testing; close RP02-A01/A02 only with evidence. |

Use the existing public map archives and manifests as the first installed
inventory source, not a software-version-keyed database requiring data
migration. Stable package IDs are \`finland.base\`, \`finland.digiroad\`,
\`finland.overview\`, \`finland.sea\`, \`finland.relief\` and \`finland.terrain\`.
The overview has a basemap dependency; its condition component additionally
requires the matching Digiroad archive. No data downloads or installation
are initiated by reading inventory. Legacy multi-country routing graph
selections need a separate adapter and are not represented by this first
inventory; do not change their existing behavior in RP02.4.1.

The first versioned inventory JSON contract is returned by
\`package_inventory(cache_root)\` and exposed via the authenticated HA API
\`GET /api/trackatlas/public-map/package-inventory\` (HA administrator only).
It reports \`inventory_version\`, available bytes at the cache filesystem
(or null), and per-package identity, region, manifest/schema and archive
size, data version (full archive checksum), dependencies and state:
\`missing\`, \`installed\`, \`invalid\`, or \`incompatible\`. Digiroad reports
condition retrieval time when known; KM10 reports its source snapshot year.
Overview availability distinguishes barriers from condition. Installed means
manifest, file size and header are readable and known dependencies match;
this is not a fresh byte-for-byte integrity verification. Installation still
requires full verification. Invalid/incompatible packages are retained.
No filesystem paths, remote URLs, credentials or private vault data are
returned. A missing older-app endpoint is unsupported, not an empty inventory.

RP02.4.2 is split into reviewable slices. RP02.4.2a adds the read-only
administrator dialog (Settings → Map settings → Map packages) and local
candidate preflight. Inventory reads the existing fixed share filenames,
checks bounded manifest/header/size, reports the candidate version, minimum
free space (archive plus import reserve), and compatibility against the
currently installed basemap. An identical version is not a new update.
A replacement basemap preview reports installed dependents that would become
incompatible. No full checksum scan, copy, deletion, or download is initiated
by the dialog; the older app reports unavailable rather than an empty map
inventory. Both host and UI use the same normalized versioned contract.

RP02.4.2b implements explicit local mutations for the six fixed packages.
The operator approves an install, update or removal with the current and
candidate archive SHA-256 identities. The HA administrator-only command API
uses a separately configured 256-bit management key shared with the
loopback app (not a HA login token). The service is read-only by default;
no commands are accepted without a matching key. Commands are bounded,
serialized, and executed off the HA event loop. Inventory reports the latest
operation state; a lost connection is not an instruction to retry. The
verified copy is published only after the checksum passes. Publication waits
for in-flight readers; managed archive requests must identify their exact
generation with If-Match, and stale versions fail rather than mixing tiles.
The overview also reports its base and Digiroad dependencies. Reopen the map
after a successful change. Removal leaves the staging files untouched, and
a durable per-package marker prevents the legacy startup importer from
reinstalling an explicitly managed package. Unmanaged packages retain the
existing first-install workflow. Incompatible base changes are blocked rather
than implicitly deleting other packages; Digiroad changes may make the
condition overview stale while keeping the independent barriers overview.
Interrupted publication restores the previous generation when the active
directory is missing. This is not a user-facing rollback history or backup
restore workflow (RP02.4.4). Real HAOS and desktop-platform validation and
release acceptance remain outstanding.

RP02.4.3 development implements a deliberately opt-in catalog. A local
`catalog.json` contains schema-1 entries for selected fixed Finland IDs, a
relative archive path, the existing package manifest, a source date, license
and attribution. An administrator configures the exact catalog SHA-256 from
an independently trusted release channel and the HTTPS origin in the app.
A checksum delivered with an untrusted catalog is not authentication.
No default origin, production catalog, signing service or license clearance
is implied. Future catalog distribution/signature rotation must be reviewed
before release. Catalog reads are local, bounded and do not initiate network
requests. The existing administrative command boundary is the only way to
start a selected download; exact candidate/current hashes are revalidated.

An interrupted transfer is stored under the backup-excluded map cache,
keyed by package identity and archive SHA-256. Resume is explicit, using a
strict HTTP Range response from the configured HTTPS host; redirects,
ambient proxies, credentials, query strings and arbitrary URLs are rejected.
Show archive size, remaining bytes, attribution, source date, dependency
effects and required space before confirmation. Verify final full SHA-256
and manifest, then reuse the existing atomic local installer. Cancellation
pauses acquisition/verification; once atomic installation starts it finishes
safely. No other package is downloaded. The current safe implementation
uses a second verified copy, requiring up to twice the new archive size plus
256 MiB of free space beyond the existing archive, minus already downloaded
bytes. Stale partials from older releases require explicit cleanup in
RP02.4.4. A server must support byte ranges and a known Content-Length.
No live network host or distribution rights have yet been approved.

#### Compatible package update discovery and notifications (approved)

After PR #128, extend RP02.4 in a separate implementation PR. The current
local pinned schema-1 catalog does not discover remote releases. The
approved successor is a small independently published, signed catalog;
it must support multiple releases per stable package identity and preserve
the software-independent artifact lifecycle. See DECISIONS.md for the
trust, refresh, compatibility, and UI policy. Do not conflate an archive
checksum/data version with an ordered release or software version.

An eligible update must be a verified newer release that the active
TrackAtlas and companion app support (package type, format/schema,
capabilities, applicable minimum software versions and dependencies).
Prefer the newest compatible candidate even if a newer incompatible release
exists. Treat unknown or unverifiable compatibility as not actionable;
use capability/schema checks for commit-based development installations,
not lexical comparison of Git SHAs. Validate on the backend at discovery,
download and installation; a stale choice must be rejected. An incompatible
candidate must not replace the current usable package.

With explicit network opt-in, check only signed catalog metadata at
startup, every 24 hours and on manual refresh. Do not download artifacts
or initiate installation. Retain the locally pinned/offline flow, respect
release authorization and license boundaries, and do not send private
data. Use a single deduplicated count of distinct installed packages
with actionable compatible newer candidates, including eligible local
updates. Exclude missing optional packs, equal or rollback versions,
blocked/incompatible candidates and invalid/unknown/expired catalog data.
Describe blocked or unavailable discovery separately, not as up to date.

Display the same count in the map workspace wrench, corresponding
settings section and Map packages launcher; use accessible translated
labels and hide zero. Refresh after an accepted inventory response or
package operation and clear state when authorization or session changes.
All updates remain explicitly authorized and independently verified.
See RP02-A04 in ACCEPTANCE.md and TESTING.md. These requirements are
approved, not implemented or released.

RP02.4.4 development adds one previous local generation per map package,
explicit restore/discard commands with exact version guards, and explicit
cleanup of retained downloads. Publication recovery verifies interrupted
archives and preserves the previous generation; corrupt candidates are
quarantined. Backed-up selection markers record the selected archive hash
or explicit removal; missing selected archives are reported, not downloaded
on restore. The inventory contract remains usable by a future desktop host.
A separate opt-in appliance graph workflow builds a checksum-approved local
public OSM PBF in a staging directory and retains the preceding graph for
rollback. Country selection, routing graph and map archives have independent
lifecycles. Normal restarts reuse existing data. The actual Valhalla builder,
HAOS restore and disk/RAM measurements remain acceptance work; see
[VALHALLA_SETUP.md](VALHALLA_SETUP.md).

**Attribution and licenses:** a square information button next to Settings
opens an offline-readable Data and licenses dialog. Keep attribution on the
map itself for active map sources; the separate dialog supplements it.
Show actual installed package source/date/license/attribution in package
metadata and the administration dialog, and preserve third-party notices.
Before distribution, verify exact providers, source release/transfer dates,
modifications, license texts and obligations for each artifact (including
derived OSM/enrichment database obligations), plus all shipped transitive
software notices. The dialog currently lists data sources and main software
dependencies; it is not a completed legal bill of materials. Official
references: [OSM attribution guidelines](https://osmfoundation.org/wiki/Attribution_Guidelines),
[Maanmittauslaitos CC BY 4.0](https://www.maanmittauslaitos.fi/avoindata-lisenssi-cc40)
and [Fintraffic Digiroad](https://www.fintraffic.fi/fi/digitaalisetpalvelut-4).
Verify pavement condition and other independent layers separately.

**Desktop boundary:** keep the versioned inventory/lifecycle contract and
package identities shared across HAOS, macOS and Windows. Pass an explicit
host-owned cache root to the domain functions; keep HA authorization,
loopback transport, backup exclusions and staging path at the HAOS boundary.
Desktop storage will use platform-specific application data directories
outside the installation, with platform-tested safe file opening and
atomic publication (including Windows open-file behavior). The existing
Linux reader uses POSIX file protection; Windows support is not yet tested
or claimed. Keep UI consumers independent of the host transport when
implementing RP02.4.2. No desktop framework or licensing runtime is selected
or introduced in this phase.

### Home Assistant OS backup and restore policy

Keep large, reproducible public map assets out of normal HA OS backups by
design, including full backups with the map/routing app selected. Preserve
all unique user data and settings in the existing encrypted vault and HA
configuration. Do not require the user to deselect an entire app or share
folder to achieve a reasonably sized backup.

- Store public PBF downloads, vector tile archives, Valhalla graphs,
  downloaded public map assets and build/update scratch files under one
  clearly separated persistent app data directory (e.g. `/data/map_cache/`).
  Use the Supervisor-documented app `backup_exclude` setting in the app
  manifest to omit this directory and its descendants. Verify the exact
  glob semantics against the supported Supervisor version; do not assume
  that an arbitrary cache path is automatically ignored.
- Do not place these large assets in the HA Core configuration directory,
  integration package, local app source folder, or backed-up shared folders.
  Keep app options, selected regions, source and build metadata, versions,
  checksums where available, and other small recovery settings outside the
  excluded directory. Do not place personal route/history/coverage data or
  secrets in that directory.
- Valhalla app 1.2.0 implements startup migration of all supported country
  selections directly below `/data` into `/data/map_cache`, preserving
  existing graphs and options. Conflicting paths stop startup; repeated
  startup resumes an interrupted sequence of directory renames. Local
  tests verify migration and manifest contents; real Supervisor backup
  filtering and restore still require verification.
- After restore on a fresh machine, detect missing public artifacts,
  redownload/rebuild the selected regions locally and show progress and
  actionable errors. Keep the recovered personal library available even if
  the Internet or map service is unavailable. Reuse an available matching
  snapshot when possible; if only a newer one is available, mark
  network-dependent coverage stale and retain the saved routes unchanged
  until explicit recalculation. A restore without map assets requires a
  download/rebuild or a separately supplied public archive for offline use.
- Verify with a real full HA OS backup and fresh restore, including the
  app, using synthetic private data: inspect archive contents for excluded
  public assets (including temporary and obsolete graphs) and required
  settings/vault data, verify the restored vault remains locked and
  accessible to its owner after unlock, and demonstrate map rebuilding
  without reimporting private history. Record actual backup sizes and
  recovery times. Host/VM snapshots outside Supervisor are separate and
  may still include the cache.

Reference: [Home Assistant app configuration — backups](https://contributors.home-assistant.io/apps/reference/configuration/#backups).

## 3. First planner: map-centered route editor

Provide a dedicated **Route planner** mode in the existing map ribbon,
as the third option immediately after **Routes** and **Heatmap**:

1. Routes
2. Heatmap
3. Route planner

Routes remains the default view when opening the integration. Initially,
reuse the current Routes button icon for Route planner and leave the
Routes icon unchanged; a possible replacement icon for Routes will be
considered separately later. Match the existing button styling, active
state, responsive layout and accessible labels (English, Finnish and Swedish).
Only the selected mode is active; entering Route planner opens the
independent planning workflow rather than selecting recorded activities.

**RP02 workspace transition:** promote the validated local-map preview to
this third mode before implementing the full route editor. Use the
existing map area instead of an independent modal, preserve the current
map layers and controls, settings, attribution and public-map package
states. Keep Routes and Heatmap unaffected and explicitly clean up
MapLibre resources on mode change, lock and unload. Support missing
packages, offline errors, theme and mobile layouts. No private geometry
or live external map requests are introduced by this transition.

**Initial Route planner workspace UI (maintainer-approved 2027-01-01):**
show only the independent local planning map and relevant shared controls.
Do not carry over recorded-activity UI from Routes or Heatmap:

- Hide the entire activity shortcut group: import (+), metadata management
  (gear), road matching and reports.
- Hide the entire activity filter ribbon (category, equipment, tags, rating,
  date, speed, filter counters and clear-filters button).
- Hide the activity-list launcher, activity count and history scope.
- Hide the entire lower-left history summary card, including home/location
  information and button, activity metrics, history status and heat legend.
- Keep the three-mode switch, branding, map settings wrench and its map
  update indicator, About, vault lock, map navigation and attribution.
  Preserve local-map layer visibility controls and package/error states.
  Persist the owner's gates/barriers, dark map, road condition, hillshade
  and contour switches in owner-specific integration options. Initially
  enable hillshade only; gates/barriers are opt-in. Restore choices on
  unlock/reload, including on another device. Diagnostic coverage is
  temporary and is not included in the persisted preferences.
  Do not show existing recorded tracks or heatmap as the initial planning
  view. A dedicated passive history overlay remains a later planner feature.

Hidden activity controls must not remain keyboard-focusable or invoke
history interactions in planner mode. On returning to Routes or Heatmap,
restore their controls and preserve existing filter state. Verify the
mode-specific layout and keyboard access at mobile and desktop widths.
Determine new route-editing controls and their layout separately with the
maintainer; do not infer them from the removed controls or implement them
in the initial workspace PR.

Keep planned routes distinct from recorded activities. The editor must support:

- Click/tap to place the start point, then click/tap successive points to
  extend the planned route using the currently selected routing mode.
- Drag an existing waypoint to move it. **Drag the route line between two
  existing waypoints to insert a new intermediate waypoint** at the chosen
  position and calculate the two replacement legs. Offer a touch and
  keyboard-accessible alternative (e.g. select a leg and place a point).
- Insert, remove and reorder waypoints; undo/redo edits. Preserve the
  unaffected legs where the network and routing settings have not changed.
- Select the default routing mode/profile for new legs and change the mode
  of any existing leg independently. A single route can alternate between
  paved, gravel, adventure and manual drawing as often as needed. Changing
  the default affects future legs only; changing an existing leg recalculates
  that leg only. Preserve other legs and their explicit settings. A split
  leg initially inherits its original mode on both sides; a subsequent mode
  change can affect either side independently. When merging adjacent legs
  with different modes, require an explicit choice of the resulting mode.
  Reversing the route must recalculate directional restrictions on routed
  legs; reverse the stored geometry of manual legs without routing it.
- Distinguish selected waypoints and editable planned geometry from all
  background features. Display the calculated route, distance and estimated
  travel time when available, with clear pending and failed leg states.
- Keep edits responsive. Preview dragging without excessive requests;
  debounce/cancel obsolete work, reject stale results and calculate final
  geometry on commit. If no valid route exists, show the failure and allow
  undo, retry or change of profile. Never silently connect by straight line.

### Address and place search (required)

- Include an address/place search in Route planner, usable on phone and
  desktop. Search street + house number + locality, town/village names
  and road names from the installed region(s). Offer clear ranked
  suggestions showing locality and distinguish ambiguous matches.
- Selecting a result centers/highlights it on the map; only explicit
  confirmation adds it as a new waypoint or inserts it into a selected
  leg. Do not silently change existing route geometry or routing mode.
- Build a reproducible local address/geocoding index from the same
  public OSM snapshot as the map and routing graph. Keep it under the
  excluded public cache; record source/version metadata outside.
  Evaluate exact/prefix and normalized Finnish/Swedish name matching,
  bounded query/result sizes, responsive suggestions and stale-request
  cancellation. Missing house numbers or ambiguous addresses are
  explicit outcomes, not fabricated coordinates.
- Searches may reveal sensitive intended travel locations. Authorized
  local endpoints only; no external geocoding, telemetry, search logs,
  persistent browser search history or plaintext private caches.
  Clear queries/results on vault lock, and reject stale responses.
- RP03 implements the search workflow and a local geocoder/index as
  a focused slice; select and validate the index technology first.
  RP02 map labels are separate from address search.

### Manual drawing (required)

- Provide **Manual / Free drawing** as a selectable per-leg mode, including
  for an existing leg that failed automatic routing or for a road missing
  from OSM. This is an explicit user decision, never an automatic fallback.
- In manual mode use the exact map coordinates selected by the user, with
  no road snapping or routing-engine request. Click/tap successive points
  to draw straight segments and add as many points as necessary to follow
  bends, junctions or arbitrary geometry. Support moving/inserting/removing
  points with undo/redo using the same editor. A continuous freehand stroke
  gesture is optional; point-by-point drawing is the initial workflow.
- Enable switching back to a routed mode for the next leg. At mixed-mode
  boundaries, preserve the manually chosen position and show any snap
  discrepancy explicitly; do not silently move manual geometry or invent
  a connector. Splitting a manual leg preserves its geometry outside the
  edited portion. Recalculations or map updates must not overwrite manual
  geometry. Editing manual coordinates remains possible without a routing
  service, provided the map/editor is available and the vault is unlocked.
- Visually distinguish manual legs from automatically routed legs; label
  them as user-drawn, not network-validated. Keep mapped gates and known
  restriction warnings visible where available. Manual drawing neither
  grants access nor verifies passability; do not present a manual leg as
  satisfying a strict surface/access rule. No automatic fallback or hidden
  bypass of a failed automatic routing constraint.

Represent a route using an ordered list of waypoints and legs between
adjacent points. Each leg retains its own routing mode, user-drawn or
calculated geometry, relevant network version when applicable, and
available attributes. Preserve manual versus calculated provenance.
Distinguish the requested point from the snapped network position; avoid
unnoticed snapping to a different road. Use revision IDs to prevent
out-of-order responses from replacing newer edits. Exact schema/API and
detailed editor layout beyond the specified map ribbon entry are implementation
decisions, not prescribed abstractions.

## 4. Routing and surface preferences

Start with the existing local Valhalla service and its route API. Validate
the installed version and motorcycle profile in practice rather than
assuming map matching guarantees suitable routing.

Required capabilities for the first useful planner:

- Fastest or shortest, prefer paved roads / avoid gravel, prefer gravel,
  and adventure (prefer suitable gravel and tracks). Support a strict
  surface constraint when selected, including **known gravel only**.
- Allow user-adjustable preferences for surfaces, ordinary roads, tracks
  and paths as applicable to the selected travel mode. Separate preferences
  from strict exclusions. Strict rules do not silently become soft rules
  when no path exists; unknown surface does not satisfy a known-only rule.
- Respect known one-way, mode-specific access, private-road restrictions,
  barriers and other routing constraints. Do not route motorcycles down
  pedestrian-only paths or bypass an access restriction due to a preference.
  A mapped route is not proof of legal access, safety or current passability.
- Allow different profiles per route leg. Design profiles independently
  from the activity categories in the library.
- Curvy-road preferences are a desirable motorcycle option once the routing
  engine behavior is verified.

Valhalla's motorcycle costing, `use_trails`, `use_highways` and related
options are candidates for the initial implementation. They are not a
guarantee of exact gravel targeting or strict exclusions. Verify surface
classification and access behavior on controlled networks and representative
Finnish roads. If Valhalla cannot supply the necessary preferences, evaluate
custom costing or GraphHopper's custom models (BRouter is another candidate).
Do not introduce a provider framework or a second persistent service until a
demonstrated limitation justifies it.

RP01 identified two concrete limitations of the tested Valhalla build:
it accepted a private destination via an `access=private` way, and returned
`paved_smooth` for that same way even though its source had no surface tag.
It also accepted gravel at a gravel destination with `exclude_unpaved`.
Retain a version-matched authoritative source-tag lookup for routing
constraints and route summaries; do not treat normalized graph attributes
as proof of known OSM surface or permission. Validate access and strict
surface constraints before accepting a calculated leg, including endpoint
exceptions. A rejected route does not establish that no compliant route
exists; evaluate constrained search/custom costing in RP04. Keep the
planner unavailable for unvalidated strict modes rather than silently
relaxing their rules.

## 5. Passive activity history — core differentiator

This is required in the first useful planner, not a stretch feature.

- Show previously imported recorded tracks behind the route being edited.
  Provide a dedicated on/off toggle independent of the gates/barriers layer.
- History is **non-interactive**: no click action, selection, popup, hover
  highlight, dragging, pointer capture or prevention of map clicks. A click
  on old geometry must add a planning waypoint as if the history layer
  were absent. Dragging planned geometry overlapping a historical track
  must insert a new waypoint on the planned leg, not select the activity.
- Use a distinct, subdued style with adjustable color/opacity as appropriate.
  Render planned geometry and its handles above history; keep relevant
  barriers and road styles readable.
- Reuse the authorized, filtered and viewport-bounded history query and
  existing recorded/accepted match display policy where suitable. Toggle
  changes must not modify activities, reset the plan or affect routing
  preferences. Off means no visible old track and no hit testing; stop
  unnecessary history queries.
- Support the existing activity category, equipment, tag and date filters
  in this view. This allows planning against e.g. only motorcycle trips
  using a particular bike. Do not require automatic road-coverage analysis
  before providing this visual feature.
- Clear history and the private editor state on lock. Do not send history
  geometry to public tile servers or use public tile archives to store it.

## 6. Route library, export and analysis

- Save, reopen, rename, edit and delete planned routes in the encrypted vault,
  with a separate identity from recorded activities. Preserve the saved
  geometry and per-leg mode/profile settings, including manually drawn
  coordinates and provenance; require an explicit recalculation of routed
  legs after map updates. Never automatically recalculate manual legs.
  Use revision checks and transactional writes.
- Offer explicit save/discard behavior for drafts. Any persisted drafts must
  be encrypted; never store them in browser local storage. Do not let a
  partially calculated or invalid leg masquerade as a complete route.
- Export a planned-route GPX by explicit owner action, initially as a
  timestamp-free track suitable for external navigation. Do not fabricate
  recorded measurements/timestamps. Warn when exporting plaintext, require
  an unlocked owner session and avoid persistent server staging. Warn on
  missing/unrouted legs and do not invent missing geometry. Include
  explicitly drawn manual geometry unchanged in the exported track, with
  a warning that it is unverified; distinguish intentional manual legs
  from failed or incomplete routing. Test GPX
  interoperability; device-specific navigation behavior is not guaranteed.
- Show total distance, estimated travel time and surface/type composition
  with explicit unknown coverage. Include manual geometry in distance;
  report its surface/access and estimated travel time as unknown unless
  separately established, and distinguish partial time estimates from
  complete route estimates. Avoid double counting when classifying
  overlapping attributes (surface and road purpose are separate dimensions).
  Elevation profile and ascent are desirable when reliable local elevation
  data is available, not invented.
- Keep original imported GPX bytes, metadata and statistics unchanged by
  route planning. The saved plan does not count as a completed activity.

## 7. History-aware exploration — later stages

The longer-term advantage is route generation that leverages the user's
own activity history:

- Prefer roads not previously visited in the selected imported history.
- Prefer previously unvisited gravel roads.
- Avoid or reduce the use of roads already traveled.
- Optionally prefer favorite or highly rated parts of previous journeys.
- Generate a round trip around a target distance (e.g. 200 km) that maximizes
  new gravel roads. Support a target share of gravel and newly explored
  segments and explain the actual result if the requested targets cannot
  be met. Treat preferences as optimization goals rather than guarantees.

This requires more than the passive visual overlay. Build on the
[exploration architecture](ARCHITECTURE.md#11-future-exploration-architecture):
map recorded traces to reference-network segments, retain partial coverage
and match confidence, version segment references with the network snapshot,
and query with the same history filters. Rebuild or invalidate stale
coverage safely on network updates. Distinguish unmatched/unknown from
unvisited; unvisited means not evidenced by the selected imported history,
not proof the user has never been there.

Compute planned route distance on previously covered and uncovered
segments, report unknown distance, and avoid double counting or overclaiming
precision. Keep coverage and favorite/rating-derived costs private and
encrypted at rest. Evaluate feasible local route costing strategies before
implementing automatic alternatives or loop optimization. Avoid unbounded
search, implausible detours and silently relaxing strict access/surface rules.

## 8. Privacy and deployment invariants

Public OSM data (source, tile archive, graph and public map assets) may be
kept outside the encrypted vault only if it includes no user information.
Never write private activity history, coverage, planned routes, waypoints
or personal navigation caches into those files.

- Private requests use the current authorized, unlocked vault API and
  transport policy, bounded validated bodies and non-cacheable responses.
  Follow the existing per-vault owner isolation; no new access privileges.
- Route calculations go from TrackAtlas backend to the configured local
  routing service; do not expose its unrestricted endpoint to browsers
  or the network. Prevent URL/request-body logging of private coordinates,
  disable request dumps and inspect service logs and temporary artifacts.
- Public tiles must not contain data derived from the user's route or
  history. Tile coordinates and viewport history can nevertheless reveal
  location; avoid logging or persisting private viewport requests.
  Bundle style, glyph and sprite resources locally. Verify that panning,
  toggles, route calculations and lock never trigger external tracking or
  private-data requests. No sensitive HA events, entities or diagnostics.
- Lock, owner revocation, unload and restart must invalidate private
  responses, clear visible/in-memory editor and history data and stop
  private jobs; no stale results repopulating the map or persisting drafts.
- Apply all existing backup, migration, access-control and testing gates;
  public map artifacts can be regenerated independently of private vault
  backups. Never require reimporting activity data to install a map update.
- Use synthetic personal routes for development, benchmarks, screenshots
  and CI. Public OSM road features are suitable as geographic test context,
  but never include the maintainer's personal track data.

## 9. Delivery sequence and acceptance gates

RP01 regional feasibility is complete as of 2026-12-29. See the
[isolated feasibility spike and reproduction steps](../experiments/route_planning/README.md)
for the prototype and evidence. RP02 is in progress, starting with the
public cache migration and declared backup exclusions, followed by the
Finland build candidate in the experiment README. Country-wide build
and browser results, HA OS backup/restore and strict routing remain
unverified.

Each slice includes tests and documentation; stop to review evidence
rather than committing to an unverified architecture.

| Slice | Deliverable | Exit gate |
| --- | --- | --- |
| RP01 Local vector map spike (complete) | Small Finnish public extract, locally served tiles, candidate renderer and styles, road/surface and barrier layers | Regional attribute, local network, emulated viewport and sampled resource checks passed; map pipeline and initial deployment direction selected after preliminary license review. Production validation remains in RP02. |
| RP02 Production map foundation | Finland install/update flow, local resources, layer controls, existing map/heatmap/history parity; RP02.3a Finnish road attributes and condition pilot, RP02.3b authenticated tile delivery | Validated enrichment coverage and accuracy, real country dataset install/update/rollback, zero artifact downloads on software update (RP02-A01), independent package lifecycle (RP02-A02), and HA OS full backup/restore with public cache excluded; preserve legacy history functions and privacy, no silent external fallback |
| RP03 Manual planner | Click/tap point editing, drag-to-insert, move/delete/reorder, undo/redo, independently selectable per-leg routing modes including free drawing, passive filtered history and gates toggles, local address/place search | Routes remains default; three ordered mode buttons with the shared Routes icon; mixed-mode routes, deterministic leg edits, exact manual geometry without snapping/routing requests, background non-interaction, local search and explicit waypoint confirmation, stale request/lock tests and mobile/desktop workflows |
| RP04 Routing profiles and route library | Validated surface preferences and strict rules, independent planned-route storage, GPX export and distance/surface/time summary | Access/unknown/no-route cases, encrypted persistence/migrations of mixed-mode routes, manual geometry preservation and export round-trip, planner acceptance |
| RP05 Road coverage | Versioned partial segment coverage and known/unknown route composition | Matching confidence, filtering, updates and distance-counting tests |
| RP06 History-aware routing | New-road preference, favorite preferences and round-trip search | Measured route quality and performance, clear trade-offs, no privacy or access regressions |

**RP02 exit gate (maintainer-approved 2027-01-02):** complete and
accept the pavement works/surface-change package with direct-source
refresh, estimated-good condition, speed limits, fuel stations and
outdoor/overnight layers in that order, before starting RP03 route
editing. Group the remaining work into the three maintainer-approved
functional PRs below; retain all source-specific acceptance and licensing
gates. Each supported dataset must support independent
installation/update/removal, compatible-package-driven layer visibility,
persisted owner preferences, local clickable details with attribution and
freshness, and Finnish/Swedish/English labels. Use the validated local
snapshot when offline; only refresh through approved source/distribution
paths. Perform combined acceptance on both reference HAOS instances
using desktop and mobile layouts, independent and simultaneous layer
visibility, condition and speed legibility, data lifecycle and
performance. No permission to release or distribute unreviewed sources
is implied.

#### Remaining RP02 implementation bundles (approved 2027-01-02)

The maintainer requested more HAOS-testable functionality in each PR.
The following sequence supersedes earlier instructions to split the
remaining datasets and related lifecycle changes into individual PRs.
Keep focused, reviewable commits and validate individual features before
integration. Begin the first bundle only after the existing pavement pilot
and cartography regression PR is merged and its required QA is confirmed.
Start each subsequent bundle from updated clean main after the preceding
bundle is merged and accepted. No change to release approval or security
and data-source acceptance gates.

| PR | Scope | Additional acceptance |
| --- | --- | --- |
| 1 — Pavement works and road condition | Three pavement-work/change layers; nationwide direct-source acquisition, local validation and owner-controlled refresh; package management and layer controls; clickable work details; estimated-good condition; localized road detail redesign; complete-road reconciliation and restored measured-width/surface display | Verify all three work families and available date fields; reject corrupt/partial refresh without replacing active data; verify passed completion date, newer measurement priority, uncertainty, source provenance and no false green on walking/cycling or gravel-conversion works; real road-width and surface transitions without fragment artifacts in both themes and on mobile |
| 2 — Speed limits | Nationwide optional package, easy direct-source refresh for seasonal limits, sign-like map labels, road detail field and legend | Confirm source freshness and seasonal limitations, simultaneous speed and measured/estimated condition legibility, no hiding of either layer, local operation and lifecycle recovery |
| 3 — Fuel stations, outdoor and overnight points | Independently managed optional POI packages; ABC, Neste, SEO, St1 and other station filters; campsites, lean-tos and wilderness huts; symbols, clickable details and layer controls | Check verified source coverage/freshness, avoid representing stale closure status as confirmed open, independent installation/update/removal and layer visibility, saved preferences, offline use and mobile/desktop interaction |

The pavement package refresh and estimated-condition logic remain ordered
dependencies *within* PR 1; whole-road reconciliation must establish
adequate matching evidence before measured styling is restored. Do not
substitute road class for a measured width in the details. Street View
remains deferred. The fuel/outdoor bundles still have independent package
lifecycles and source/license review. The grouped PRs do not authorize
a companion version release, Docker image publication, or public data
distribution; each still requires its own applicable approval and QA.
Complete combined HAOS acceptance on both reference installations before
RP03.

RP03 uses the full available application viewport, alongside Routes and
Heatmap, rather than a test-map dialog. Only shared controls that are relevant
to planning should carry over; planner-specific tools belong to the planner
workspace. Detailed control placement, responsive layouts and interactions
will be designed separately before implementation.

RP03 and RP04 together deliver the first useful planner; exercise a small
route API probe already in RP01 to identify any major engine restrictions.
RP05/RP06 are not prerequisites for manual history-aware planning.

### Cross-cutting validation

- Small synthetic network cases: parallel roads, intersections, one-way
  restrictions, motor vehicle bans, private road/gate, disconnected gravel,
  missing surface tags, mixed modes, and route reversals. Verify that
  preferences affect results and strict filters report failure when needed.
- Mixed-mode editing cases: route -> manual -> route, change one existing
  leg without changing others, default changes affecting new legs only,
  split/merge, undo/redo, reverse, snap discrepancies and failed routing
  followed by explicit manual drawing. Verify no routing calls or snapping
  for manual legs, exact manual geometry after save/reopen and GPX export,
  unknown classifications, and no fabricated bridges across failed legs.
- Public Finland map sample: confirm roads, tracks, paths, gates and
  unknown markings are consistent with source tags; test zoom and
  selection, snap distances and map/graph version mismatch.
- Browser tests at mobile/tablet/desktop sizes, light/dark modes,
  mouse/touch/keyboard interaction, responsive drag editing and visible
  state/errors. Test overlapping histories, toggles, existing heatmaps
  and map queries; no unverified Companion App compatibility claims.
- Verify failure handling during map service outage, build interruption,
  insufficient storage, route failures, rapid edits and lock during a
  request. Verify encrypted route data and no plaintext staging or logs.
- Follow [TESTING.md](TESTING.md) and [ACCEPTANCE.md](ACCEPTANCE.md),
  record actual environments, commands and results in PROGRESS.md, and
  record justified technical choices in DECISIONS.md.

## References and candidates

- [OpenStreetMap highway](https://wiki.openstreetmap.org/wiki/Key:highway),
  [surface](https://wiki.openstreetmap.org/wiki/Key:surface),
  [tracktype](https://wiki.openstreetmap.org/wiki/Key:tracktype) and
  [barrier](https://wiki.openstreetmap.org/wiki/Key:barrier) tagging.
- [Geofabrik Finland](https://download.geofabrik.de/europe/finland.html).
- [Valhalla route API](https://valhalla.github.io/valhalla/api/route/api-reference/),
  [local setup](VALHALLA_SETUP.md) and
  [Finland graph size comparison](https://routing-earth.com/graphs/finland).
- [MapLibre style specification](https://maplibre.org/maplibre-style-spec/),
  [Planetiler](https://github.com/onthegomap/planetiler),
  [custom basemap generation](https://docs.protomaps.com/basemaps/build)
  and [PMTiles](https://docs.protomaps.com/pmtiles/).
- [GraphHopper custom models](https://docs.graphhopper.com/guides/custom-model).

### RP02.3a national enrichment package

Following ADR-061, the completed Finland reconciliation is packaged
independently from the public OSM base map and optional contours.
`run_country_digiroad` reads only verified national candidate shards,
retains accepted observations and explicit surface conflicts, and
publishes a vector PMTiles overlay and manifest only after tile decoding.
The manifest binds the package to the source OSM snapshot and source
retrieval periods. Native z10–14 limits duplicated detail; the renderer
can overzoom. It is not a routing graph or proof of current road access.
National preview integration, measured package size, dataset license
review and production installation are still gated on verification.


### RP02.3b.1 — HAOS local basemap development preview

The first runtime slice uses a separately installed schema 5 Finland
PMTiles package, a loopback-only companion app reader, and bounded HA
authenticated HTTP ranges. The public package is separate from the
integration software and all private activity data. Existing historical
matching and history views retain their behavior. The experimental
dialog is intentionally limited to the public OSM basemap; optional
Digiroad, contour and barrier overview delivery follow after measuring
the real host baseline. See VALHALLA_SETUP.md for manual import and
validation. This is not a production package lifecycle implementation.

### RP02.3b.3 — Terrain presentation and condition freshness candidate

Keep sea, generalized elevation colors and detailed contours independent
of the basemap and Valhalla graph. Sea must use actual coastline-derived
water polygon geometry; unrepresented neighboring land stays neutral.
The optional KM10 elevation package is an always-visible generalized
visualization when installed, not an elevation measurement layer for routing. Keep roads, labels and
restriction symbols legible above terrain. Contours are independently
optional and off by default. Display road-condition package retrieval
date (not measurement or publication date) when condition is enabled;
do not infer freshness from the app build or install time. Test the
real packages for coastline accuracy, regional coverage, visual
readability, storage/RAM and offline behavior before acceptance.


### RP02 — pavement works and surface change pilot

Use the public nationwide WFS endpoint
`https://avoinapi.vaylapilvi.fi/vaylatiedot/ows` (WFS 2.0.0), without an
API key, for these layer families in the `hanketiedot` namespace:

- `paallystystyot_tiet` — road paving works.
- `paallystystyot_kavelyn_ja_pyorailyn_vaylat` — walking/cycling paving works.
- `paallystetty_tie_soratieksi` — paved road conversion to gravel.

At the time of research the corresponding `_nykyinen_vuosi` collections
were titled 2026. Do not hardcode the current-year alias when retrieving a
historical year: discover the actual 2026 title through capabilities, and
fail on missing/ambiguous matches. The provider may switch aliases in
January; the new-year datasets can initially be empty. Download all
features in EPSG:4326 GeoJSON, page by stable fid, verify nonempty counts
against WFS hits, reject duplicate IDs and recheck layer identity/count
before accepting files. This is a completeness guard, not a transactional
snapshot of a daily changing service. Store locally outside the repo.
Do not commit raw downloads. Record dates, attribution and checksums for
subsequent conversion. Source [metadata and license](https://avoindata.suomi.fi/data/fi/dataset/paallystystyot/resource/79384d2c-dafc-407f-9edf-63dd9dc3328e).

The pilot is non-production. Inspect attributes, geometry, feature counts,
coverage and actual encoded size before choosing packaging and cartography.
The source groups both plans and performed work, so it is not evidence of
current surface or access. See ROADMAP.md and DECISIONS.md.

The downloaded 2026 snapshot (2027-01-01) contains 4,683 features
(4,180 + 471 + 32) and 6,123,477 GeoJSON bytes. All three archive
checksums and feature counts match the local download manifest. Eleven
road-paving records carry 2027 start/paving dates; all gravel-conversion
records lack start/completion dates. Preserve the source collection year
and reported dates independently, and distinguish unknown work status
from completion. Do not treat the collection year as every feature's
execution year. The local pilot combines the validated three snapshots into
one 6,134,592-byte GeoJSON (980,708 bytes when gzip-compressed in the build
measurement), preserving all 4,683 source IDs and geometry without tile
simplification. Use three independently selectable dashed, offset line
layers with localized details. Colors identify source families, never
work status, condition or access. The compact GeoJSON is the initial
candidate for locally refreshed data; PMTiles size and browser/HAOS
performance have not been measured. Reconsider encoding only if measured
resource use warrants it. See the [pilot procedure](../experiments/route_planning/README.md#national-pavement-works-pilot).

#### Pavement feature details (approved 2027-01-01)

- A click or tap on a pavement-work or paved-road-to-gravel feature shall
  open local feature details. Preserve the source attributes when building
  the display dataset. Present the project name, source collection year,
  reported start/paving/marking/completion dates, contract identifier,
  regional authority, region, municipality, road number, carriageway,
  start/end road address, lane, lane length, most recent source update,
  work method and source attribution where supplied. Localize field labels
  in Finnish, English and Swedish; retain source values and distinguish
  source schedule dates from verified completion, and retrieval date from
  source update date.
- Missing dates or other optional attributes do not invalidate otherwise
  valid features or suppress their map display. Show available information,
  omit empty detail rows and do not invent dates, status or current surface.
  Preserve valid zero values. Never require external requests to retrieve
  these details or infer separately supplied road-address lookup data.
- The 2026 downloaded road-paving feature fid 369 (Perähuhta - Vojakka)
  matches the maintainer's source screenshot, including road number 54,
  contract PR00062573 and reported schedule dates. The gravel-conversion
  feature fid 201 (SORATIEKSI Palojoki 1) has road 13233, lane length 1160 m,
  municipality Jämijärvi and work method Karhinta, but no schedule dates
  or contract identifier. Use synthetic analogues of these cases to test
  full and partial feature details; preserve independent source features
  even when several share a project name or contract.


#### Direct-source refresh (approved 2027-01-01)

Use the same fixed public WFS collection families as the pilot. Fetch
and validate complete nationwide snapshots in the companion, outside
the Home Assistant event loop; do not make per-viewport queries. Do not
require a new integration or app release or signed TrackAtlas artifact
for a compatible source-data revision. Handle year rollover by resolving
collection metadata; retain last year's snapshot and do not substitute
an empty or partially fetched new year for an accepted snapshot. When
the source returns a valid nonempty current-year collection, make its
year explicit and preserve historical years separately.

- Manual refresh is explicit; automatic updates default off. Proposed
  opt-in daily refresh must be validated against source limits/terms and
  HAOS resource budgets before enabling. Bound time, memory, byte/feature
  counts, concurrency and retries; allow cancellation. Do not refresh
  as a side effect of software installation, update, reload or map pan.
- Verify collection identity, scope, field types, unique IDs, geometry,
  counts and local hashes. Use a staged snapshot, atomic replacement and
  recoverable previous data; never destroy the current package on failure.
  No private data leaves the host. Store public cache outside backups.
- Distinguish the last successful retrieval, source-reported update dates,
  source year, and latest failed attempt. Show stale/offline status without
  blocking existing data. The source can update daily, not necessarily
  every individual feature. No new-data badge solely from elapsed time.
- Independent layer toggles, clickable details, explicit attribution and
  manual removal remain available offline. The signed TrackAtlas artifact
  catalog continues to serve other prepared packages; this source pathway
  neither uses nor changes their trust boundary. Test source/schema
  changes, year rollover, partial/empty responses, offline and interrupted
  refresh, update failure and no hidden network on software updates.

#### Estimated pavement condition after resurfacing (approved 2027-01-02)

After the optional pavement works/change package and direct-source
refresh are accepted, derive a separate display-only condition estimate
for matching paved-road sections. The purpose is to bridge the lag
between resurfacing and publication of updated pavement measurements.
Never modify the original published condition class or claim a verified
measurement or live road condition from a project schedule.

| Source evidence for the matched section | Displayed road condition |
| --- | --- |
| Planned or ongoing paving | Original published condition |
| Reported paving completion date has passed, with no contradictory evidence | Estimated good (existing green condition color) |
| Paving completion date missing, invalid or not yet passed | Original published condition |
| A published condition measurement is known to be newer than paving completion | Newer measured condition |

Use the reported **paving completion date**, not the project start,
marking completion, source update/retrieval date, collection year or a
future scheduled date. Evaluate date-only values in Finland's local
calendar; a date equal to today has not yet passed. An explicit ongoing,
cancelled or postponed status, when supplied, takes precedence over a
past planned date. Preserve the source's date semantics: a past
scheduled completion is an assumption, not confirmation of performed work.

Match only the affected road sections with validated overlap, road
address/number, direction and lane/carriageway evidence where available;
reject ambiguous matches and never extend the estimate to adjacent or
unmatched road sections, ramps or parallel paths. Walking/cycling
projects must not improve the motor-vehicle road by association.
Conversion from paved road to gravel is not resurfacing evidence; do
not invent a change or completion from missing dates. Conflicting or
later surface-change evidence must not result in an unjustified green
estimate. Preserve segment boundaries and the underlying matched
condition information.

A known newer measurement always wins (including a poor class). Keep
measurement observation date separate from dataset retrieval/update
date; do not infer measurement order from retrieval time. Where the
observation date is unknown, any estimate based on a passed paving date
must explicitly disclose that the original measurement date/order is
unknown. Do not silently present it as a new measurement. Where
date-only observations are simultaneous and order cannot be established,
retain the measured class. The estimate must never worsen an existing
good class or alter source surface, access or routing decisions.

Show estimated-good using the existing green color in the independent
Road condition layer, in both detailed and overview rendering where
supported. The condition legend and local clicked road details must
distinguish measured good from estimated good, explain the estimate
basis, and retain the original published class, available measurement
date, reported paving date and source. No estimated tint when the
condition layer is off. Recalculate deterministically from the current
validated local snapshots and date after source updates, without a new
software release; retain existing local/offline, atomic refresh,
authorization and privacy requirements. Removing or invalidating the
pavement package restores the unmodified measured presentation.

Before accepting the feature, use synthetic cases covering past,
today/future and missing dates; planned, ongoing and cancelled works;
newer, same-day and unknown-date measurements; partial, parallel and
ambiguous segment matches; walk/cycle and gravel-conversion features;
source refresh, removal, rollover, both map detail levels and localized
provenance. Confirm the semantics and validity of actual source
attributes and matching coverage in the pavement pilot before enabling
the estimate. No change to Valhalla routing, legal access, or advice
about safe travel is authorized.

#### Planner workspace interaction (2027-01-02)

The local planner opens clicked road and gate details using available
source attributes; missing values are not invented. Gate clusters zoom
rather than presenting an individual gate. Turning off gate visibility
removes gate interaction. Road condition coloring is independent of road
feature selection. The last active planner/history mode is restored after
unlock or reload without saving map position or route geometry. Returning
to history restores its prior filters; the explicitly selected history
mode takes priority. The mode selector displays all three labels in every
view, including narrow mobile screens.


### RP02 — Road readability and additional optional map layers (approved 2027-01-02)

The maintainer approved the following work after the existing route planner
interaction PR (#136) has merged. First implement the style-only refinement
from a clean, updated main branch in its own PR; then resume the already
approved pavement work, followed by speed-limit, fuel-station and
outdoor/overnight-location work. The later approved implementation bundles
in section 9 govern PR grouping. Iterate the style after visual HAOS QA.
These approvals do not waive data license, schema, compatibility, security,
package distribution or release acceptance gates.

#### Road readability

- Use the existing motorway stroke width at each zoom as the reference
  (100%). Draw paved motorways at 200%. For both golden main and smaller
  numbered paved roads, accepted widths below 650 cm / 650–699 cm / at least
  700 cm use 100% / 150% / 200%. Their compatible-enrichment base stroke
  is 100%, so no measured overlay can be narrower than the underlying road.
  Without compatible enrichment, retain the earlier 150% main / 100% smaller
  fallback. With enrichment, unmatched golden roads remain at the neutral
  100% base; an explicit surface correction without width may retain the road
  class fallback. The maintainer specifies the brighter
  motorway `#FE7F01`, main and smaller numbered paved roads `#F4D03F`, and
  known ordinary gravel/unpaved `#155DFC` palette. Add a one CSS-pixel casing
  on each side of the ordinary non-blue road stroke, 30% darker in each RGB
  channel (rounded): motorway `#B25901`, golden paved `#AB922C`; derive the
  corresponding darker casing from other retained ordinary road colors.
  No casing on blue gravel/unpaved strokes. Retain the narrower light
  residential/service colors and track/path patterns. Test the new palette
  in both themes; iterate dark-theme adjustments only if visual QA warrants.
  Do not copy a third-party style.
- The current national OSM tile schema and Digiroad overlay have `highway`
  but not road-number `ref`. In the first style-only iteration use the
  existing motorway, trunk, primary, secondary and tertiary classes (and
  links) as the available hierarchy; tertiary is the initial proxy for
  smaller numbered roads. Do not claim exact road-number coverage or
  classify all unclassified or unknown roads as numbered. Evaluate whether
  retaining `ref` in a future compatible archive revision is worthwhile.
- Use blue for known gravel/other unpaved ordinary roads. Retain the
  independent OSM/Digiroad surface rules; select a visibly wider stroke
  when an accepted matching fragment supplies a positive `width_cm`:
  below 450 cm narrow, 450–599 cm intermediate, 600 cm and above wide.
  Respect the maintainer's final request that nothing is narrower than its
  underlying stroke: use the existing class-specific blue road stroke as
  100%, with 100% / 170% / 240% width steps (the requested 50:85:120 ratio
  normalized to the base). Unknown/unmatched width retains its base stroke;
  do not infer actual width from surface, grade, condition or road class.
  Tune ratios after visual QA rather than claiming physical scale. Avoid
  changing track/path presentation or stretching matched attributes into
  gaps. If a valid surface correction replaces a non-blue base, its solid
  blue stroke must cover the old casing; this exceptional width floor can
  exceed the nominal width step, without a contrasting blue casing.
- After visual review, the maintainer requested ordinary roads with unknown
  or other surface to use the narrowest class-specific gravel stroke
  (100%, blue, without casing). Do not apply larger measured width steps
  to an unknown surface solely because a width match exists. Preserve
  source classifications, diagnostics, details and routing decisions;
  accepted clear Digiroad surface observations retain precedence.
  The legend explicitly describes the unknown-surface display assumption.
- Apply equivalent styles to base roads and Digiroad surface corrections,
  including casing and feature hit areas. Keep condition, contours,
  hillshade, roads, gate symbols and labels legible independently and
  together; retain the existing visibility and owner preference behavior.
  No changes to routes, road access, routing costs or map package contracts
  in the style-only PR. No new archive download solely for a style change.

#### HAOS visual regression correction (2027-01-02)

The previous per-fragment style described above produced jagged width steps
and false-looking alternating asphalt/gravel sections. Inspection of the
national OSM archive also found both explicit asphalt and missing surface
tags on Rehakantie and Kartanontie. The schema-1 Digiroad archive cannot
establish a single reconciled width or surface over a complete OSM road;
overpainting short independently matched fragments is not a reliable fix.

For the installed schema-1 packages, temporarily supersede the fragment
styling rules above: retain all source observations in feature details,
optional coverage diagnostics and measured condition. Draw the base road
with a stable highway-class width, keeping the approved colors and casing.
Paved motorway/trunk/primary use 200%, secondary 150%, tertiary 100% of
the original motorway stroke. Known unpaved main classes use 240%, regional
and connecting classes 170%, others 100% of their original class-specific
stroke. The legend describes visual classes, not measured metres. Missing
surface tags on numbered-class roads and residential/living streets use
the corresponding paved visual class; an explicitly tagged unpaved
surface stays blue. Other unknown surfaces remain blue at the base width.
This is presentation only, not a confirmed surface, road width, access or
routing decision. No archive or routing change; the independent pilot
remains available to investigate candidate matches.

Restore measured-width and Digiroad surface rendering only after designing
and testing a reconciliation on complete road geometry, including real
surface transitions, split ways, junctions and source conflicts. Preserve
the approved measured cutoffs as the target rather than silently presenting
class-based width as an actual measurement. Retest the supplied HAOS visual
sites, both themes, and mobile pinch/pan before acceptance.

#### Width distribution evidence (national Digiroad snapshot)

Read-only analysis of the actual `roads.gpkg` used to create the national
Digiroad archive `91ff234a0a13` (558,223,666 bytes). GeoPackage SHA-256
`d2dedae00dc97737e19d845f48c13e2a223c59d0b01d276a49bf53590022e775`
matched its `gpkg.json` manifest; the width source was
`digiroad:dr_leveys`, retrieved 2026-12-29. The archive's ordinary-road
blue visual category uses a clear matched Digiroad unpaved code 3 first;
where no clear surface code is available, the OSM unpaved group is used.
Exclude tracks and paths, matching the ordinary-road style. Sum the
unclipped EPSG:4326 fragment lengths on a sphere (mean Earth radius
6,371.0088 km), before vector-tile subdivision; count each input fragment
once instead of counting duplicate tile occurrences. This is coverage in
the enrichment input, not a census of all Finnish gravel roads or a
physical-width survey. Report explicit source-code 3 separately from the
broader OSM fallback category. Do not infer access or condition from width.

| Width | Digiroad code 3 (km) | OSM unpaved fallback (km) | Combined (km) |
| --- | ---: | ---: | ---: |
| Under 4.5 m | 979.109 | 77,839.115 | 78,818.224 |
| 4.5–under 6 m | 10,841.009 | 17.768 | 10,858.777 |
| At least 6 m | 8,314.702 | 85.015 | 8,399.717 |
| Unknown/nonpositive | 33.923 | 299.182 | 333.105 |
| Total | 20,168.743 | 78,241.080 | 98,409.823 |

Source-code 3: 41.23% of fragment length has a width of at least 6 m;
53.75% is 4.5–under 6 m. In the combined visual category the corresponding
shares are 8.54% and 11.03%; 80.09% is narrower, 0.34% unknown within
this input. The large fallback difference means the apparent narrow
width prevalence must not be extrapolated to all OSM roads. Widths stored
in the selected input ranged from 200 to 850 cm; no independent survey
verification or coverage claim outside the matched input. The approved
450/600 cm cutoffs are suitable starting points for visual iteration.

#### Paved width distribution evidence

Same GeoPackage and length method as above, excluding link/ramp classes
and motorways, using clear paved source codes 1/2/99 or OSM paved where
there is no clear source code. Highway is an approximation, not an exact
road-number classification (trunk/primary/secondary versus tertiary).

| Width | Main roads (km) | Smaller roads (km) |
| --- | ---: | ---: |
| Under 6.5 m | 6,728.788 | 13,397.173 |
| 6.5–under 7 m | 4,248.196 | 4,821.887 |
| At least 7 m | 11,881.759 | 1,228.250 |
| Unknown/nonpositive | 671.422 | 541.467 |
| Total | 23,530.165 | 19,988.777 |

Width present on 97.15% and 97.29% of the respective input lengths. Main
roads have a larger wide class (50.5%) than smaller ones (6.1%). The two
approved cutoffs apply equally across gold road classes so the same
reported width has the same visual step. The class-based fallback is not
a width observation.

#### Speed limits (separate future package)

- Use validated Finland-wide Tievelho collections for state roads with
  regular and winter/darkness limits; evaluate coverage gaps (including
  municipalities) and other permitted sources separately. Do not assume
  actual seasonal change dates. Explicit summer/winter selection and
  owner-triggered refresh directly from the source; optional automatic
  refresh defaults off and requires source/terms and HAOS validation.
  Keep public data local, verify schema and complete snapshots, preserve
  prior valid data on failure, show provenance and retrieval/freshness.
  Do not require software releases for compatible data refreshes.
- Independent speed/condition toggles, both simultaneously readable:
  condition color in the central stroke, distinct speed palette on the
  outside, with separate legends. Use circular sign-like labels (yellow
  field, red rim, black numeric limit) at suitable zooms with collision
  suppression and avoid tile-boundary duplicates. The marker denotes the
  limit on the road section and not the physical location of a sign.
  Respect source segmentation/direction; unknown stays unknown. Display
  available regular/seasonal limits and source in clicked road details.
  Posted signs remain authoritative; no routing safety guarantee.

#### Fuel stations and outdoor/overnight locations (separate future packages)

- Finland fuel-station package with separately selectable ABC, Neste,
  SEO, St1 and other stations. Use OSM brand/operator normalization,
  fuel types and station attributes where present. Investigate permitted
  operator feeds or permission to verify operating status; public station
  search pages are not redistribution or automated-fetch permissions.
  Exclude confirmed closed/nonoperating sites from the active layer and
  distinguish unknown or unverified listings explicitly; do not claim
  real-time pump availability. Handle closures/rebranding, distinguish
  heavy-vehicle-only or non-petrol sites and show available opening hours,
  fuels/services, address, source and verification date in details.
  User-triggered independent source refresh; optional automatic refresh
  only with the same validated local lifecycle and terms as above.
- Separate Finland outdoor/overnight-location package with independently
  selectable campsites, lean-tos and wilderness huts. Evaluate LIPAS
  (including outdoor-interest locations), Metsähallitus and OSM permitted
  sources, verify coverage, access/booking, source terms, duplicates and
  closure/status semantics. Display available service and source details,
  including free/paid or reservation requirements when supplied; never
  infer unrestricted use or actual availability. User-triggered refresh
  and optional validated automatic refresh as above.
- No extra external calls on map pan or private route requests. Preserve
  offline maps, existing owner layer choices and local package validation,
  signed distribution requirements where applicable, backup exclusion and
  release gates. Localize control labels in Finnish, Swedish and English.


### RP02 — Road feature details and deferred Street View (2027-01-02)

Redesign the existing road feature details in fi/sv/en before RP03; show
meaningful available fields (name, road class, reported surface, actual
measured width, condition and provenance) rather than raw technical field
names. Preserve unknown/conflicting values and separate assumptions from
source observations.

The maintainer deferred Google Street View because reliable keyless
availability checking has not been established. Google's official
[Maps URLs](https://developers.google.com/maps/documentation/urls/get-started#displaying-a-street-view-panorama)
can open a panorama without a key, but do not return availability.
The documented [Street View Static API metadata](https://developers.google.com/maps/documentation/streetview/metadata)
can verify nearby imagery, but requires API credentials and Google Cloud
billing setup despite metadata queries themselves being documented as free.
Neither a shared nor a user-supplied key is approved at this stage.

Do not infer Street View coverage from highway class or gravel width
(e.g. above 4.5 m). These are not evidence of available imagery on the
selected road. Do not show guessed or unverified links, add a Google
credential setting, perform Google requests, scrape coverage, or embed
imagery. Street View is not a prerequisite for closing RP02 or starting
RP03.

Revisit only if a reliable, documented, acceptable-cost and privacy-reviewed
availability mechanism is available and the maintainer explicitly approves
it. If later approved, open verified Street View in a new browser tab
using an isolated external link, not an embedded panorama. Mobile OS
link handling and proximity/same-road limitations would need verification.
Never send private activity data or route geometry to Google. No Google
runtime integration has been implemented.

#### Reconciled road display and estimated condition (RP02 bundle 1)

The schema-2 implementation supersedes the earlier proposed neutral base
when enrichment is installed. The nationwide conservative match has sparse
complete-way coverage; keep the accepted class-based map as the minimum.
The complete-way display layer may widen it using the approved measured
classes or add a clearly agreed missing surface. Widths remain visual,
not physical. The widest gravel class (class-based fallback or certified
wide measured way) retains its blue #155DFC fill and gains a one-pixel
dark #0F41B0 casing on each side. Other gravel classes, unknown surfaces
and track/path styles remain without casing. Road details retain the actual
measured range and raw source observations.

Schema-2 overview references are tied to the exact schema-2 Digiroad and
base archives. The estimate layer is green only for eligible matched
class 1–3 fragments, using address containment plus close geometry
agreement, both directions on an undivided road, and a past reported
completion date. It does not replace the original measurement, imply
actual work completion, infer a measurement date, or change routing.
Uncertain evidence, missing relevant gravel conversion years, incompatible
packages, a newer measurement or a resource-limit failure keep the measured
condition visible. The 2026 source snapshot is the first acceptance case;
historical road years without an available conversion dataset currently
prevent the estimate. The separate installed work overlays continue to
be available independently. Recalculate for active local source generations
and Finnish calendar date, with no external map/viewport requests.

HAOS acceptance: test existing schema-1 packages before upgrading,
then install matching schema-2 Digiroad and overview packages, refresh
2026 road/cycling/gravel work sources, check condition and work toggles
independently, compare original/estimated condition details, remove or
restore a work source and verify the estimated layer disappears or
recalculates. Check prior problem roads (Rehakantie, Kartanontie and
Helsingintie), major and minor gravel casing, both themes, pan/pinch,
and persistence across reloads. New data and companion releases require
separate maintainer approval; no automatic replacement of existing packages.

For the first HAOS condition-estimate comparison, the verified 2026 pilot
snapshot and national schema-2 references reproduced these example
fragments as of 2027-01-02. Coordinates are latitude, longitude (WGS84);
zoom in closely, turn off the work overlay when inspecting the condition
feature, and compare the reported original class with the estimated green
stroke. The live source may have changed since that snapshot.

| Road | Fragment coordinate | Original class | Reported paving date |
| --- | --- | --- | --- |
| 110 | 60.376631, 22.957418 | 3 | 2026-08-17 |
| 54 | 60.826580, 24.020760 | 3 | 2026-09-07 |
| 52 | 60.749753, 23.433794 | 1 | 2026-10-12 |

These are reference sample points, not proof of actual work completion
nor a claim that the entire road qualifies. Repeat after temporarily
removing the installed gravel-conversion evidence; the original measured
condition should remain, and the estimate should return on reinstallation
of compatible evidence.
