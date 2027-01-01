# Set up Valhalla for TrackAtlas on Home Assistant OS

Valhalla matches GPX positions to roads using OpenStreetMap data on your Home
Assistant machine. TrackAtlas sends coordinates to the local service when you
start matching. Start with a synthetic GPX while TrackAtlas is in development.

## Install the app (new installations)

The supported installation path is the **TrackAtlas Apps** Home Assistant
repository. No Samba share or ZIP download is required for a normal install.

**Already using a local Valhalla Finland / Valhalla for TrackAtlas app?**
Do not uninstall it, reset its data or start the store app alongside it.
Read [migration from an existing local app](#rp0253--offline-local-to-store-migration)
first. Older installations (including 1.0.0) require a separately validated
upgrade path; the reference migration only covers 1.6.0/1.6.1.

1. In Home Assistant, open **Settings → Apps → Install app** (older versions
   say **Add-ons → Add-on Store**).
2. Open the menu and choose **Repositories**. Add:

   `https://github.com/jvuotila/TrackAtlas-Apps`

3. Find **Valhalla for TrackAtlas** in TrackAtlas Apps and install it
   (published app version 1.6.1 at the time of this guide).
4. In the app's **Configuration** tab select the countries you need
   (Finland, Sweden, Norway, Estonia). Save the settings.
5. For a new installation only, start the app. Open its **Log** tab and
   wait for the road downloads and graph build to complete. Large selections
   need more disk space and memory. Existing compatible graphs are reused
   on subsequent starts.

The first routing setup and separately installed public map packages are
different operations. The software image does not include map archives.
Do not enable unattended updates until compatibility is accepted.

## Connect TrackAtlas and try a match

Add this to Home Assistant's `configuration.yaml` and restart Home Assistant.
If you already have a `trackatlas:` section, add the port inside it.

```yaml
trackatlas:
  road_match_port: 8002
```

Open TrackAtlas, filter to a fresh synthetic GPX on a road in a loaded country,
and open **Integration settings → Local road matching**. Enable **Use
road-matched geometry**, choose the travel profile, then click **Match new
filtered tracks**.

- **Saved matches** have accepted geometry for the selected travel profile.
- **No reliable match** means Valhalla did not return an acceptable match.
  Those routes keep their recorded geometry. Use **Retry unmatched** after
  changing coverage or fixing the Valhalla setup.
- **Not checked** includes newly imported GPX files. Import does not run
  matching. Click **Match new filtered tracks** after importing when you
  want the new tracks matched. Earlier rejected attempts from builds that
  did not save outcomes may initially appear here.

The summary applies to the activities loaded by the current map filters.
A batch runs from the open panel, one activity at a time. If you reload or
close the panel, completed results are kept and you can continue with
the remaining tracks. Original exports and activity measurements use the
recorded GPX.

## Update the app or add countries

For a store-managed app, use Home Assistant's native app update control.
TrackAtlas is updated separately through HACS; a TrackAtlas update does
not update Valhalla automatically. The integration's administrator-only
Software versions card can offer explicit native updates when its
eligibility checks pass. Preserve a full backup (including an offline
VM/disk snapshot where available); the public map cache is excluded from
Supervisor app backups. Production software-update preservation acceptance
remains pending.

For an earlier local installation, follow the migration section below
rather than uninstalling the app or installing over its existing files.
The local ZIP is a developer-only path, not the normal installation workflow.

To change coverage, open the app's **Configuration** tab. Add or
remove countries there, save and restart the app. A new combination may build
a new graph; existing compatible graphs are reused. In TrackAtlas, use **Retry unmatched** to try previously rejected
tracks with the expanded coverage. The app combines country extracts into one
input when their [snapshot timestamps agree](https://docs.osmcode.org/osmium/latest/osmium-merge.html).
If its log reports different snapshots, retry later after Geofabrik finishes
publishing updates.

## Public map data and backups (RP02)

The development app version 1.2.0 moves existing country graphs from
`/data/<country-selection>` to `/data/map_cache/<country-selection>` on
startup, including graphs for currently unselected countries. This is a
same-filesystem rename rather than a copy. Existing country configuration
(`/data/options.json`) remains outside the cache.

The manifest declares `map_cache` and `map_cache/**` as Supervisor backup
exclusions. The cache is dedicated to public, reproducible data. Never put
private tracks, route drafts, vault files, secrets or unique settings there.

- A successful app start is necessary to migrate the old graph directories.
  Backups created before migration may still include them.
- If an old directory and its destination both exist, startup stops rather
  than choosing between them or deleting either copy. Inspect the app log
  and resolve the conflict before retrying.
- Before RP02.4, restoring without a public graph caused a normal startup
  download/rebuild. With the RP02.4.4 selection metadata present, recovery
  instead requires an explicit graph build request; see the independent
  graph workflow below. A brand-new, unmanaged routing installation retains
  its initial setup behavior.
- The previous app version does not use the new cache path. Do not silently
  downgrade it; a rollback needs a deliberate cache migration.

**Validation pending:** local tests establish the migration behavior and
manifest contents, not Supervisor's actual backup filter. Before relying
on this policy, use a disposable HA OS instance containing synthetic
activity data. Upgrade and start the app; verify matching still works and
existing graphs are reused. Create a full backup including the app,
inspect the app data archive for absence of the public cache and presence
of configuration, then restore to a fresh instance. Confirm the vault
locks normally, the selected public graph is reported missing and no build
or download happens until explicitly requested. Record backup sizes,
recovery time and the tested Supervisor version. Host or VM backups
outside Supervisor may still include the cache.

## Troubleshoot

- **The app doesn’t appear in Local apps.** Check that the copied folder is
  directly inside the `local_apps` or `addons` share, with `config.yaml`
  directly inside `valhalla_finland`. Refresh the app store.
- **TrackAtlas only shows setup instructions.** Make sure the port is under
  `trackatlas:` in `configuration.yaml` and restart Home Assistant.
- **The app starts but matching fails.** First check the app log. From the
  HA OS host shell, run `curl -fsS --max-time 5 http://127.0.0.1:8002/status`.
  Valhalla version JSON confirms the service responds. A terminal in a
  container with a separate network may see a different loopback address.
  Verify road coverage with a fresh synthetic match. See the
  [Valhalla status API](https://valhalla.github.io/valhalla/api/status/).
- **You already run Valhalla.** Use its configured port. TrackAtlas expects
  the service on IPv4 loopback from Home Assistant Core. Keep the listener
  on loopback and turn off request-body logging. Valhalla’s
  [container documentation](https://github.com/valhalla/valhalla/blob/master/docker/README.md)
  covers other regions and deployment methods.


## RP02.3b.1 experimental Finland basemap

Use app 1.3.1 or later for the separate loopback-only read service on port 8003.
Version 1.3.0 used exception syntax unsupported by the app Python runtime;
1.3.1 also validates both Python service files during the container build.
The integration exposes bounded authenticated byte ranges through HA; the
browser never needs direct access to either Valhalla port. The historical
matching port remains 8002. This is a development preview, not a released
Route Planner or automatic package manager.

1. Install the compatible TrackAtlas custom component and restart HA Core.
   For a new installation use the repository instructions above; for an
   existing local app use the validated migration path. This preview
   section documents developer-era map staging, not routine app updates.
   Do not uninstall or reset existing app data.
2. In Samba's `share` share create `trackatlas-map-import`. Copy the
   already-built schema 5 Finland PMTiles archive and its corresponding
   `map.json` into that folder (the archive must be named
   `finland.pmtiles`, not nested in `map_cache`). Allow the transfer to
   complete before restarting the app. Use the archive and manifest from the same verified build directory.

3. Restart Valhalla and check its log for
   `TrackAtlas Finland basemap installed and checksum verified.`
   The importer verifies SHA-256, size and the PMTiles v3 header and
   publishes the cache atomically in `/data/map_cache/planner-finland`.
   No replacement occurs if a package has already been installed.
   A failed import does not stop the historical routing service.
4. After the successful import, remove **only the two staging copies**
   from `share/trackatlas-map-import`. Do not delete the installed
   app cache. The staging share can be included in HA backups; avoid
   creating backups while the temporary large archive is there.
   The 2.11 GB base requires roughly 4.23 GB of temporary storage while
   both copies exist, in addition to the existing Valhalla data and
   working space. The importer checks for an extra 256 MiB of free space.
5. Unlock TrackAtlas and select **Local map (test)** next to Routes and
   Heatmap. The initial benchmark location is Tervakoski. Test zooming,
   panning, gate visibility and dark mode. The status shows the first
   ready time and rendered road-feature count. This view does not
   display private activities, enrichments, contours, or the
   lower-zoom barrier overview yet.

If it reports an unavailable service, check the app log and port 8003
for conflicts. If the archive is missing, verify the staging names and
restart. No automatic download is triggered. A damaged installed
package or package replacement requires manual maintenance in this
prototype; do not delete the cache to update merely the software.

For the hardware baseline, record HA host architecture, CPU, RAM,
storage and current Core/app versions; measure idle vs open map,
pan/zoom and simultaneous HA workloads. In browser DevTools, verify
`/api/trackatlas/public-map/finland.pmtiles` responds with HTTP 206,
not a whole archive, and no external tile requests. Verify matching and
Routes/Heatmap still work before marking this phase passed.

## RP02.3b.2 development increment: optional Digiroad and overviews

The candidate app 1.4.0 retains the independent Finland basemap and graph
cache. Stage the existing, verified pair `digiroad.json` and
`digiroad.pmtiles` in `/share/trackatlas-map-import` (no subdirectory).
The optional archive is imported into `/data/map_cache/planner-digiroad`
only if its manifest matches the installed base OSM SHA-256 and size.
A restart reuses the installed archive without copying or downloading it.
Do not overwrite or uninstall the base. Allow the staging copy to finish;
its temporary storage is in addition to the cached copy. On successful
import, the log says `TrackAtlas Digiroad installed and checksum verified.`
The staging copies may then be manually removed.

The experimental UI exposes independent surface additions/conflicts, raw
surface coverage and condition toggles, all off by default. It distinguishes
missing candidate data from ordinary base geometry and identifies the
measurements as non-live, non-access information. The detailed PMTiles
layer starts at zoom 10 (minor roads at zoom 12 according to the source
schema). The optional overview package enables condition from z8 and
clustered barriers from z8 (individual detailed barriers at z12).

Generate the overview on the preparation machine, not on HAOS:

```sh
uv run --locked python -m experiments.route_planning.run_haos_overviews \
  --base /path/to/base/map_cache \
  --digiroad /path/to/digiroad/map_cache \
  --output /path/to/new/overview-package
```

The two inputs must contain the existing archive and manifest pairs.
Install the prototype Node dependencies first. Stage `overview.json`
and `overview.zip` beside the Digiroad pair. Restart the app (no graph
rebuild or base replacement). The log should report
`TrackAtlas overview installed and checksum verified.` The independent
cache is `/data/map_cache/planner-overview`. Barriers require the matching
base; broad condition requires the matching Digiroad archive as well.
Without the optional package, the previous detailed layers still work.
This increment is not yet a tested HAOS deployment or production release.

## RP02.3b.3 candidate: independent elevation and sea packages

The candidate app version is 1.5.0. The light basemap uses #f2f3f2;
existing land-cover green and road colors remain unchanged. Previously
installed base, Digiroad and overview packages are not replaced.
The condition toggle displays the last condition-source retrieval date
from the installed Digiroad manifest (browser-local date), or explicitly
states that it is unknown. This is not the road measurement or publication
date; recent paving may not be reflected.

The following package pairs are independently optional, staged in the same
`/share/trackatlas-map-import` directory and installed into separate public
caches on app restart:

| Package pair | Installed cache |
| --- | --- |
| terrain.json + contours.pmtiles | planner-terrain |
| relief.json + relief.pmtiles | planner-relief |
| sea.json + sea.pmtiles | planner-sea |

Use the existing KM10 contour package directly. No KM10 re-download or
routing graph rebuild is necessary. For each import, allow free space for
both staging and the new installed copy plus the 256 MiB reserve; keep a
verified copy on the preparation machine. Only remove staging files after
successful import has been confirmed. Backups exclude the installed public
caches. Contours are initially off and independently selectable.
Installed elevation colors and sea geometry are always drawn below roads;
without these packages the map uses its regular base style.

Build the elevation colors on the preparation machine with Docker and
prototype Node dependencies installed:

```sh
uv run --locked python -m experiments.route_planning.run_haos_terrain \
  --km10 "$HOME/trackatlas-rp02-finland-terrain" \
  --work "$HOME/trackatlas-rp02-finland-relief"
```

This verifies the already downloaded KM10 snapshot and generalizes it to
a 250 m grid, then packages seven elevation bands (0–100–200–400–600–
800–1000–1300 m, with extremes clamped). It is an overview visualization,
not a new elevation analysis dataset.

Sea requires a separate Coastline-derived OSM water polygon shapefile
(e.g. OSM Data's water-polygons-split dataset, with its Shapefile
sidecar files). Do not use administrative boundaries, an OSM coastline
line layer, or zero altitude as a substitute for sea geometry. Use an
extracted local source and retain its original provenance and license:

```sh
uv run --locked python -m experiments.route_planning.run_haos_terrain \
  --sea-shapefile /path/to/water_polygons.shp \
  --work "$HOME/trackatlas-rp02-finland-sea"
```

The build clips sea data to 15–35 E, 54–72 N. Host builds completed:
sea 58,589,422 bytes and relief 3,495,659 bytes. Checksums, sample
geometry and an offline overview render passed. Actual HAOS rendering,
performance and deployment remain to be verified.


### RP02.4 development: local package preflight

The development inventory UI (not yet released) is under TrackAtlas settings,
Map settings → Map packages, for HA administrators. It checks installed and
locally staged packages in the existing `/share/trackatlas-map-import` folder
without importing or altering them. It reports sizes, versions, free space,
source compatibility and affected dependencies. A preview is not a checksum
verification. The released 1.5.0 app does not expose this inventory; the view reports unavailable.

### RP02.4.2b development: opt-in local package management

The local package-management UI is available with the RP02.4 integration
and app 1.6.0. Open Settings → Map settings → Map packages. Until paired,
the inventory is read-only and the setup instructions explain the following
steps. Generate a unique random 256-bit management key on a trusted machine:

```sh
openssl rand -hex 32
```

Keep it private. Add the generated value to HA's `secrets.yaml` as
`trackatlas_map_management_key`, then add the key reference to the existing
`trackatlas:` section (do not duplicate the section) of `configuration.yaml`:

```yaml
trackatlas:
  map_management_key: !secret trackatlas_map_management_key
```

In the Valhalla app Configuration, set `map_management_key` to the same
value. Restart the app and HA Core after saving. Do not share the key in
screenshots, logs or support requests. It grants only public package
management, not private vault access. It is an appliance-local control
credential and must be replaced if disclosed. Without a matching key,
inventory is read-only and existing first-install behavior remains.

Stage the fixed manifest and archive filenames in the same share directory.
In Map packages, check the candidate version, size and compatibility, then
confirm Install, Update or Remove for that package. Only one operation
runs at a time; the UI may be closed while a verified copy is in progress.
Refresh if the outcome is uncertain; do not blindly retry. No command
downloads external data or changes the Valhalla routing graph. Managed
packages do not reimport automatically after removal, even when their
staged files remain. This also applies following backup restore (the markers
are retained but the reproducible archives are backup-excluded); install
them explicitly from the staged archives. Reopen the map after changes.
For the earlier RP02.4.2b candidate, the first-install paths for
unmanaged packages were unchanged. RP02.4.5 restricts automatic local
staging import to a previously unused map installation; once any package
has been selected, install further optional packages explicitly from Map
packages. The dialog identifies missing package filenames and explains that
public distribution is not yet available without an approved catalog.
Full rollback and catalog behavior is described below. Real HAOS local
installation, contour removal/reinstallation and restart functional tests
passed (see PROGRESS.md); production acceptance remains open.


### RP02.4.3 development — approved catalog downloads

No production catalog or hosting service is configured by default. Local
staging remains supported. To test with an independently authorized HTTPS
server, stage a schema-1 `catalog.json` in the same read-only share directory.
For each supported ID, supply an absolute-origin-relative archive path
(e.g. `/releases/finland/sea.pmtiles`), its unmodified existing manifest,
source date in YYYY-MM-DD format, license and attribution fields. The
top-level keys are `catalog_version: 1` and `packages` (array); each package
has exactly `id`, `path`, `manifest`, `source_date`, `license`, `attribution`.
Use a test artifact, not a publicly redistributed production package, until
the package-specific license and distribution review is complete.

Obtain the SHA-256 of the trusted catalog through an independent trusted
channel. In the Valhalla app Configuration configure `map_catalog_sha256`
and `map_catalog_origin` (HTTPS hostname only, no path or credentials).
Restart the app to accept the new catalog configuration. The paired
management key from RP02.4.2b remains required. Catalog updates require
approval of a new pin; nothing is fetched merely by restarting the app.

Open Map packages, inspect the source, version, remaining download and
required free space and select Download and install. The server sees
ordinary HTTPS connection metadata, not activity history or HA credentials.
The download is streamed into the backup-excluded cache and can be paused.
Select the same package and version to resume. The server must return
correct Content-Length and 206 Content-Range on resume; a range-ignoring
server is rejected rather than silently retransferring the entire archive.
Once installation begins it finishes independently of the dialog. A corrupt
full transfer is reset without replacing an installed package. The old
version remains until the verified new archive is published. Allow up to
twice the candidate size plus 256 MiB beyond the installed files; cleanup
of old abandoned partial versions and rollback history are RP02.4.4.

### RP02.4.4 development — recovery and rollback

The RP02.4 review-hardening app version is 1.6.1. Update the integration and
companion app together; retain all installed map archives and graph data.

Each successfully replaced map package retains one preceding verified
generation under the excluded cache. Map packages shows its version and
size, Restore previous version and Delete previous version. Restoration
checks the exact current and previous versions, compatibility and available
space; it verifies a fresh staging copy before publication. It needs one
additional previous-archive-sized copy plus 256 MiB during the operation.
Removal of the active package does not silently delete the retained copy.
Delete retained download releases a specific paused or abandoned download.
Neither cleanup command removes the supplied files in the read-only share.

Small per-package markers outside the excluded cache retain the desired
archive SHA-256, or explicit removal. Existing installed packages are
adopted on startup. From RP02.4.5, automatic import from the local share
is allowed only on a previously unused map installation (no installed
package and no managed markers). Stage all desired initial packages
together, or use Map packages to install additional packages explicitly.
An old staged optional archive must not be reimported by a software
restart. After backup restore the inventory identifies missing
selections; the administrator explicitly installs a verified local candidate
or approves a matching catalog download. No automatic transfer is started.
Update TrackAtlas and the app together because managed archive reads are
version-pinned. A corrupt interrupted candidate is quarantined under
`.failed-<kind>` for manual inspection; the verified old generation is
restored. No private activity data is involved.

#### Valhalla routing graph (experimental appliance maintenance)

The graph is maintained independently of the six map packages. A normal app
restart or update reuses the active graph. Each country selection has its
own active graph, one previous generation and backed-up recovery metadata.
A managed graph missing after backup restore does not download automatically;
the public map service starts without routing until an explicitly requested
graph build completes. Never change the country list merely to update a
graph.

The administrator supplies a trusted public OSM PBF covering exactly the
selected countries, merged beforehand for a multi-country selection. Place
it in the read-only share as `graph-finland.osm.pbf`, or for example
`graph-finland-sweden.osm.pbf`. The app does not infer geography or snapshot
consistency from the filename. On the Mac calculate the file SHA-256 with
`shasum -a 256 <file>`; generate a unique 16-character hexadecimal request
nonce using `openssl rand -hex 8`. Set the Valhalla app configuration field
`routing_graph_request` to
`update:finland:<64-character-sha256>:<16-character-nonce>` (substitute the
actual sorted country selection). Restart the app once.

The one-time request is consumed before copying/building. The existing
graph remains on disk while the isolated candidate is built, checked for
configuration and readable tar contents, and published by same-filesystem
renames. Map and routing services are temporarily unavailable during this
maintenance restart. The 2× PBF preflight is only a minimum; graph builders
can require substantially more disk/RAM and time. A failed build is not
automatically retried; inspect the app log and use a new nonce to request
a retry. Clear the setting after the operation is verified.

To restore the previous graph, use
`rollback:finland:<previous-source-sha256>:<new-nonce>`. For a retained old
graph whose PBF identity was not recorded, use 64 zeroes in place of its SHA
(the explicit legacy identifier). This swaps the previous and current graph
without acquiring new data. The graph source identity is not a cryptographic
hash over the generated graph; actual routing smoke tests must verify the
build. Do not copy graph directories manually while the app runs.

This path is a development candidate, not an instruction to deploy before
integration tests. The pinned real Valhalla image, graph-generation path
compatibility, HAOS restart/restore and peak storage need validation before
RP02.4.5 acceptance.

### Damaged package recovery

When the inventory identifies an invalid generation, an administrator can
explicitly quarantine it from Map packages. The command checks the damaged
fixed-file identity again before moving it; it does not delete the data or
replace a usable previous generation. Quarantined files remain under the
app's backup-excluded map cache and still occupy disk space. Afterward,
explicitly restore the previous version or install a verified candidate.
A damaged dependent must be addressed before changing the basemap. Review
remaining quarantined data before manually reclaiming disk space.

An incomplete active routing graph can be replaced by an explicitly
approved build while preserving the incomplete data separately. Saved
selections are not changed by an ordinary restart if a different cached
version exists. Inspect the reported mismatch and explicitly restore or
approve a new version. These recovery changes require the matching
integration and companion app 1.6.1; no production HAOS acceptance
or release is asserted by local tests alone.

## RP02.5 — app store distribution

The app sources remain in `custom_components/trackatlas/valhalla_finland`.
Do not maintain a second copy. The maintainer generates a clean distribution
repository from a reviewed source revision:

```sh
uv run --locked python scripts/package_valhalla_app.py /tmp/trackatlas-app-store
```

The destination must not exist. The generated repository is published at
`https://github.com/jvuotila/TrackAtlas-Apps` (first release 1.6.1). It contains
only the public app configuration, runtime sources and software notices,
not map archives, graph extracts, secrets or user data. The local ZIP
endpoint remains available for developer testing of local app sources;
it is no longer linked from the normal TrackAtlas UI. Developers can
also work directly from the source directory. The generated manifest references the multi-arch
image `ghcr.io/jvuotila/trackatlas-valhalla`, tagged by app version.

The **Build Valhalla app image** GitHub workflow runs source validation and
builds and smoke-checks native amd64 and arm64 images without starting the
entrypoint. Nothing is published by default. After maintainer authorization,
run the workflow on main with `publish` enabled. It publishes the version
manifest only after both native builds succeed, and refuses an existing
version tag. Confirm that the GHCR package is public and both architectures
can pull the version without credentials, and verify the
[exact software provenance, notices and corresponding source links](valhalla-distribution/README.md).
The native build checks the reviewed Ubuntu package versions and runtime
Valhalla/Osmium tools. Any drift must be reviewed before a new release.
Keep source access available for as long as distributed binaries require it.
Only then publish the matching configuration and release notes to the store
repository. Never publish a config pointing at a missing or private image.

A **new** HAOS installation adds its stable repository
URL via Settings → Apps → Install app → Repositories. Install Valhalla for
TrackAtlas and choose coverage in its configuration. The Supervisor offers
future app updates through its native update UI; it pulls software images,
not TrackAtlas map archives. HACS/Marketplace still manages the integration.
Catalog/map versions remain separate. Do not enable unattended app updates
until compatibility and interrupted-update behavior are accepted.

**Existing local installs: do not uninstall the original app or run both apps concurrently.**
The Supervisor prefixes the slug with a repository ID derived from its URL;
`local_valhalla_finland` and a store-installed `valhalla_finland` therefore
have separate data directories. Both also bind host ports 8002 and 8003.
A normal update under the same slug preserves `/data`; a change of slug does
not imply a migration. A Supervisor backup deliberately excludes
`map_cache`, so a backup/restore alone is not a cache migration. Validate a
one-time offline migration on a disposable HAOS with no live port conflict,
retained original data, and verified selection markers and public file hashes
before inviting existing users to switch. Do not grant the integration host
filesystem/Docker access, or weaken Supervisor protections for migration.

The cross-slug migration was accepted on the reference HAOS/Proxmox
appliance on 2026-12-31 (see below). The in-integration store update UI
and broader production qualification remain separate gates.

### RP02.5.3 — offline local-to-store migration

**Reference HAOS acceptance complete (2026-12-31):** local Valhalla 1.6.0
was migrated to store Valhalla 1.6.1 on HAOS 18.4/Proxmox without rebuilding
the graph or downloading map archives. Preserve the local app until all
checks and rollback pass on each installation. This result is not general
production qualification for all hardware or future versions. If the appliance can be snapshotted, take an offline VM/disk
snapshot including app data; a Supervisor backup alone excludes the map cache.

The migration helper is a standalone, standard-library Python script:
`scripts/migrate_valhalla_cache.py`. It is not executed by either app or HA.
Use the already installed store image with its entrypoint overridden. No
network or Docker socket is exposed to the helper. It checks every source
cache file (including inactive graph selections, previous package generations
and retained downloads), the active package archive SHA-256 values and the
selected graph, and refuses configuration or selection mismatches. It first
reports the required and free space, and only writes on an explicit
`--copy` invocation. The original directory is mounted read-only and kept
intact, so the rollback procedure does not depend on copying data back.
Unlike a rename-only approach this requires room for a second complete cache
and a 256 MiB reserve plus per-file overhead. **If space is insufficient,
stop; expand the test disk rather than delete valuable cache files.**

Preconditions, in order:

1. Record the six installed package versions, test local maps and routing,
   and record the old graph evidence (see TESTING.md). Verify the local app
   is 1.6.0 or 1.6.1 and the store app is 1.6.1. Do not start the store app.
2. In Supervisor, configure identical country selections, management key and
   catalog settings; clear `routing_graph_request` in both apps. Do not share
   these settings in logs or chat. Disable automatic boot and watchdog on
   both, ensure no package operation is running, and stop both apps.
   If a successful stop leaves the **old** app in Supervisor's `error`
   state, the host operator must independently verify that both Valhalla
   containers are absent in `docker ps -a` and that no running container
   mounts either app data directory. Only a host wrapper that checks these
   conditions immediately before the operation may pass
   `--old-error-confirmed`. The new app must still be `stopped`; both
   must have manual boot and watchdog disabled. Never pass the flag merely
   because Supervisor reports an error, or while there is any uncertainty.
3. On the isolated test host's existing local console, identify the exact
   old and new Supervisor slugs (not their duplicate friendly names) and
   verify their data directory locations. Use only already-authorized host
   access; do not enable SSH, disable protection, expose Docker or grant
   privileged access to the integration just to migrate. The HAOS console
   can enter the host shell via `login` at the `ha >` prompt; see the
   [developer documentation](https://developers.home-assistant.io/docs/operating-system/network/).
   HAOS 18.4 uses `apps/data` and `ha apps info`; verify on the actual host.
4. Copy **only** the reviewed migration script to the test host's share,
   e.g. `/mnt/data/supervisor/share/migrate_valhalla_cache.py`. Verify
   the exact script checksum against the reviewed source. Do not stage
   credentials or copy `options.json` into share.

Example host-console preflight, replacing the new slug with the actual
Supervisor value and verifying the data paths and target image locally first.
This reads Supervisor options via a pipe directly to the helper; do not run
the raw app-info commands separately in a logged console.

```sh
OLD=local_valhalla_finland
NEW=REPLACE_WITH_EXACT_STORE_SLUG
DATA=/mnt/data/supervisor/apps/data
SCRIPT=/mnt/data/supervisor/share/migrate_valhalla_cache.py
IMAGE=ghcr.io/jvuotila/trackatlas-valhalla:1.6.1

# Verify directories exist and belong to the exact apps before proceeding.
# --mount (unlike -v) refuses a nonexistent source rather than creating it.
test -d "$DATA/$OLD" && test -d "$DATA/$NEW" && test -f "$SCRIPT" || exit 1
docker image inspect "$IMAGE" --format '{{.Id}}' || exit 1

# Both app-info responses are read from stdin. Never echo their options.
{ ha apps info "$OLD" --raw-json; ha apps info "$NEW" --raw-json; } |
  docker run --rm -i --pull never --network none --read-only \
    --mount "type=bind,src=$DATA/$OLD,dst=/old,readonly" \
    --mount "type=bind,src=$DATA/$NEW,dst=/new,readonly" \
    --mount "type=bind,src=$SCRIPT,dst=/migration.py,readonly" \
    --entrypoint python3 "$IMAGE" /migration.py /old /new \
    --old-slug "$OLD" --new-slug "$NEW"
```

The preflight is strictly read-only. Check all expected package digests,
graph archive digest, `fits: true`, and the reported bytes. A new installed
app may have no on-disk options file until first start; use Supervisor's
current options rather than creating or editing that file manually. A
nonempty destination, unexpected Supervisor response, unavailable source
or any mismatch blocks the operation. Do not bypass these checks.

After reviewing successful preflight on that **same** offline test appliance,
run the same command with the destination mount writable (omit only its
`,readonly`) and append `--copy` to the Python arguments. Recheck that both
apps are stopped before invocation, keep both stopped until the helper exits
successfully with `copied: true`, and retain the output locally. The copied
cache is staged and verified before its atomic directory publication;
selection markers are copied without overwriting. The old app's data and
Supervisor-managed options are untouched. A failed/interrupted copy may
leave a staging directory and/or new target markers. The helper refuses an
automatic retry against a populated destination. Do not start the new app
or delete anything; retain the old app and inspect the failed destination
offline. To restore service, start only the old app. Cleanup/retry requires
separate explicit approval of the failed **new** destination.

After successful copy, start only the store app. Confirm no download/build
messages in the log, all six original map package versions and the same graph
digest, map/routing smoke tests and matching settings. Stop the store app
before testing rollback by starting the old app. Repeat store startup and a
HAOS restart, with only the store app set to auto boot. Do not uninstall the
old app until the maintainer explicitly accepts the migration and separately
authorizes reclaiming its duplicate storage. Use Supervisor to uninstall the
exact old slug, not a manual recursive deletion of its private data. If a
new app cache was created before migration, keep its separate quarantine
until the same acceptance and explicit cleanup approval. Reverify the
store app and the original archive digests before and after each cleanup.
Do not remove the VM snapshot as part of this operation.

The reference run verified 1,448 files, all six map archive SHA-256 values
and the 1,422-tile graph, successful road matching and map layers, rollback
to local 1.6.0, repeat cutover, and a full HAOS restart with only store
1.6.1 auto-starting. After explicit maintainer approval, the old app and
separate 1.3 GiB quarantine were removed and all seven archive hashes
verified again. Free space increased from 14.4 to 22.8 GiB. See PROGRESS.md
for the recorded evidence and remaining gates. The migration script does
not add a UI, alter HA permissions or require a new Valhalla software release.

### RP02 compatible map-package update discovery (development)

The existing pinned schema-1 local catalog remains supported. The new
schema-2 metadata discovery requires a companion app built from the
updated source and a compatible TrackAtlas integration; the already
published 1.6.1 image does not implement it. No new app release, trusted
publisher or distribution service is configured by this change.

For a controlled test, an administrator must independently obtain the
publisher's P-256 public key (base64-encoded DER SubjectPublicKeyInfo),
configure `map_catalog_public_key` and the approved HTTPS
`map_catalog_origin`, and explicitly set `map_catalog_auto_refresh: true`
in the companion app configuration. Keep the existing management pairing.
Restart the app. A signed catalog takes precedence over the local pin;
a failed signed catalog does not silently fall back to another publisher.
Turning off auto-refresh restores the local/offline workflow, including
the independently configured schema-1 pin if present.

The publisher serves exactly `/catalog.json`: a JSON object with
`payload` and `signature`, both base64 strings. Sign the exact UTF-8
payload bytes using ECDSA P-256 with SHA-256 (ASN.1 DER signature).
The private signing key must stay with the approved publisher and never
be distributed with the app, integration, or map files. The payload is
a JSON object with exactly these fields:

- `catalog_version`: 2.
- `sequence`: positive, monotonically increasing integer for each catalog
  revision. Reusing the sequence for different content is rejected.
- `expires_at`: UTC expiration timestamp in YYYY-MM-DDTHH:MM:SSZ format.
- `packages`: array of immutable release records (up to 128). Each record
  has all schema-1 fields plus `release` (positive ordered integer,
  increasing per package ID), `schema`, `capabilities` (currently
  `["map-catalog-v2"]`), `minimum_trackatlas` and `minimum_valhalla`
  (stable major.minor.patch version or null when no numeric minimum is
  required). Dependencies are validated from the embedded package manifest.

Keep identities and release ordering immutable, including earlier
releases needed to identify installed archives. Use supported schema
values 5 for base and 1 for the other five existing package kinds.
Unknown IDs, schemas or capability requirements are not offered.
The development integration's Git revision or unverifiable release
version cannot satisfy a numeric minimum; only confirmed running,
matching HACS stable release metadata is used. Capability-only releases
can still be evaluated without a numeric minimum. The companion app
obtains its stable version from its own baked configuration.

Metadata checking retrieves at most 512 KiB at startup and roughly daily;
the Refresh button also requests a check, coalesced with active checks
and rate-limited to one attempt per 30 seconds. No package is downloaded,
rebuilt or installed by discovery. The host sees ordinary HTTPS request
metadata only. Redirects and system proxy configuration are not followed.
The high-water sequence and payload digest persist under /data per
configured origin and public key. An expired, invalid, unavailable or
disabled catalog yields no confirmed notifications. The installed map
archives are unchanged. Origin or key rotation requires explicit
administrator configuration using independently trusted information;
any new trust identity begins a separate sequence history. Restore of
an older backup or loss of the trust checkpoint cannot guarantee
retention of a newer high-water mark.

The map wrench, Map settings and Map packages launcher show the same
nonzero count of distinct installed packages with actionable newer
compatible releases. A staged local package matched to an ordered
signed release is checked again on approval and before publication.
Other local replacements remain explicit manual operations. Exact
archive checksums, storage, dependency and recovery rules still apply.
No production catalog or distribution rights are implied; complete
RP02-A04 and real HAOS verification before release.
