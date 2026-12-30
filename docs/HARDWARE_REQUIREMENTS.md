# TrackAtlas — Home Assistant OS hardware planning

**Status: draft, 2026-12-30.** These are candidate planning profiles, not
tested minimum requirements or a support promise. Publish verified minimum
and recommended configurations before the production route planner release.
The Mac Studio development VM is not a representative Home Assistant host.

## Deployment profiles (proposed)

| Profile | Candidate host | Host RAM | Free SSD space before enabling profile |
| --- | --- | ---: | ---: |
| Activity history / lightweight | 64-bit ARM or x86-64, e.g. Raspberry Pi-class host | 4 GB | Depends on private history and backup retention |
| Local Finland basemap and optional Digiroad | 64-bit ARM or x86-64, SSD recommended | 4–8 GB | 12 GB |
| Full Finland planner, local Valhalla and optional contours | 64-bit four-core or better mini-PC-class host; prefer x86-64 for initial reference benchmark | 8 GB | 20 GB minimum planning allowance, 32 GB recommended |
| Heavy usage, additional historical matching countries or concurrent services | More capable mini-PC/server | 16 GB or more | Measure selected Valhalla graphs; 32 GB is not a multi-country matching guarantee |

RAM refers to total host RAM, not memory reserved for TrackAtlas. Other
integrations, apps, recording and backup tasks share the same resources. The planner is Finland-only; additional Valhalla country
graphs are for historical matching and require separate storage.
Free space is additional to the existing HA installation, private history,
container images and backups. These targets deliberately leave room for
updates and rollback; they do not represent measured peak consumption.
Do not declare a Raspberry Pi unsupported merely because it is slower than
a Mac. Verify lightweight and full profiles independently; no commitment
to full-planner performance on any Pi model yet. The current Valhalla app
declares amd64 and aarch64; that declaration is not runtime evidence.

## Measured public Finland packages

| Artifact | Bytes | Approx. decimal GB |
| --- | ---: | ---: |
| OSM basemap | 2,112,122,695 | 2.11 |
| Digiroad | 558,223,666 | 0.56 |
| KM10-derived contour lines (optional) | 1,775,074,866 | 1.78 |
| Base + Digiroad | 2,670,346,361 | 2.67 |
| All three map packages | 4,445,421,227 | 4.45 |

Nationwide Valhalla graph, address-search index, container image, private
history and installation/update peaks are additional and not measured by
this table. A previous ~1 GB nationwide graph estimate is not a verified
TrackAtlas graph size.

## Architecture constraints

- Keep basic activity history independent of optional local map, terrain,
  road enrichment, search and routing packages; unavailable or uninstalled
  modules must not prevent use of unrelated functionality.
- Prefer verified ready-to-use country packages prepared outside HAOS.
  Map preparation, GDAL, Planetiler and national graph generation are
  materially different workloads from serving installed artifacts.
  Do not make full builds mandatory on resource-limited HAOS hosts.
- Serve viewport tiles using bounded reads; avoid loading complete map
  archives or country condition datasets into RAM. WebGL rendering is
  primarily client-side, but tile processing, storage, vault operations
  and local Valhalla still consume host resources. Measure both sides.
- Preflight per-package installation and staging/rollback space, show
  actual selected download size, and refuse unsafe operations cleanly.
  Avoid silent background re-downloads. Network/offline and backup rules
  remain unchanged (RP02-A01/A02).
- Home Assistant is the primary workload. Bound expensive jobs, limit
  concurrency, allow cancellation/resume, and leave capacity for HA
  automations; no silent swap/disk exhaustion or repeated crash loops.
  Defer automatic hardware-based feature restrictions until supported by
  measured evidence.

## Reference benchmark matrix before publishing support

Test on the maintainer's real HAOS installation as the initial baseline,
then at least one lower-resource 64-bit ARM/SSD host if available and a
representative 8 GB x86-64 mini-PC. Record model/CPU, cores, total and
available RAM, architecture, storage medium and free space, HAOS/Core/
Supervisor versions, VM limits, existing workloads and package versions.
Use synthetic activities and public map data.

Run both base-only and full selected Finland packages; no contours/routing
in the lightweight profile. Compare cold/warm map load, pan/zoom and
regional barrier/condition views, repeated route requests and matching of
representative synthetic tracks, place/address search when implemented,
batch imports, install/update/rollback and restart/offline reuse. Test
especially with ordinary HA automation/recorder activity alongside the
TrackAtlas workload. Separately time any optional build operation.

Measure host CPU, peak RSS/available RAM, disk peak and I/O, route and tile
latencies (median/p95), map load/interaction and browser memory on a
desktop and a phone; check that HA remains responsive, no OOM or unexpected
restart occurs, and no existing data is modified/lost on resource failure.
Record actual results in PROGRESS.md and agree numeric pass limits before
declaring support. Report only proven hardware/feature combinations.
