# Set up Valhalla for TrackAtlas on Home Assistant OS

Valhalla matches GPX positions to roads using OpenStreetMap data on your Home
Assistant machine. TrackAtlas sends coordinates to the local service when you
start matching. Start with a synthetic GPX while TrackAtlas is in development.

## Install the app

1. Open TrackAtlas and unlock your vault. Go to **Integration settings →
   Local road matching → Set up road matching**.
2. Select the countries you need (Finland, Sweden, Norway, Estonia) and
   select **Download Valhalla app**. Unzip it. You should have one folder
   named `valhalla_finland` containing `config.yaml`, `Dockerfile`,
   `run.sh`, `map_cache.py`, and `public_map.py`.
3. If you have not already done so, install and start **Samba share** in
   Home Assistant. On a Mac, press **⌘K** in Finder and enter
   `smb://homeassistant.local` (or use your HA host's address). Open
   **local_apps**, called **addons** on older versions. Copy the entire
   `valhalla_finland` folder into that share. The Home Assistant
   [local app guide](https://contributors.home-assistant.io/apps/first-app/#1-get-access-to-the-local-apps-folder)
   also explains how to reach the folder with Terminal & SSH.
4. In Home Assistant, open **Settings → Apps → Install app** (older versions
   say **Add-ons → Add-on Store**). In the store menu, choose **Check for
   updates**. Under **Local apps**, open **Valhalla for TrackAtlas**, select
   **Install**, then **Start**.
5. Open the app's **Log** tab. Wait for the road downloads and graph build
   to complete. Large selections need more disk space and memory. If this
   is your first install, start with the country where you will test. The
   app keeps built graphs for reuse on later starts.

Home Assistant Core and the Supervisor have separate filesystems. TrackAtlas
prepares the ZIP and can’t normally write into the Supervisor’s local app
folder. You only need to copy the app folder when installing or updating its
files.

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

If you installed the earlier **Valhalla Finland** package, copy the new
`valhalla_finland` folder over the earlier app files. It uses the same app
identifier. In the app store, check for updates, then update the app.

Once the updated app is installed, open its **Configuration** tab. Add or
remove countries there, save and restart the app. A new combination builds a
new graph. In TrackAtlas, use **Retry unmatched** to try previously rejected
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
- If a new app installation is restored without a public graph, normal
  startup downloads the selected OSM extract and builds the graph again.
  This requires network access and sufficient working storage.
- The previous app version does not use the new cache path. Do not silently
  downgrade it; a rollback needs a deliberate cache migration.

**Validation pending:** local tests establish the migration behavior and
manifest contents, not Supervisor's actual backup filter. Before relying
on this policy, use a disposable HA OS instance containing synthetic
activity data. Upgrade and start the app; verify matching still works and
existing graphs are reused. Create a full backup including the app,
inspect the app data archive for absence of the public cache and presence
of configuration, then restore to a fresh instance. Confirm the vault
locks normally and the public graph rebuilds. Record backup sizes,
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

1. Install the updated TrackAtlas custom component and restart HA Core.
   Download and extract its updated Valhalla app ZIP with your current
   country selection. Copy all five files over the existing local app folder
   and update the app in the App Store; do not uninstall or reset its data.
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
