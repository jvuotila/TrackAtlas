# TrackAtlas

TrackAtlas is a privacy-first Home Assistant custom integration for importing, storing, visualizing, and exploring personal activity history through interactive maps, heatmaps, and statistics.

TrackAtlas is designed to be activity-agnostic. It is not limited to a single use case such as motorcycling, cycling, hiking, or paddling. Users define their own categories, equipment, tags, and metadata.

> [!WARNING]
> TrackAtlas is under active development and is not yet a production release.
> GPX import, encrypted vault storage, activity management, maps, heatmaps,
> reports, and poster creation are implemented, but release validation remains
> incomplete. Use synthetic activity data until the security and privacy
> acceptance gates have been verified. See [development progress](docs/PROGRESS.md)
> and the [acceptance checklist](docs/ACCEPTANCE.md) for current limitations.

---

## Goals

TrackAtlas aims to provide:

- A privacy-first and local-first architecture
- Encrypted storage for sensitive personal location history
- Manual import of activity files such as GPX
- Interactive route maps and heatmaps
- Filtering by date, category, equipment, tags, rating, and favorites
- Editable activity metadata without modifying original track data
- Responsive user experience for both mobile and desktop
- English, Finnish and Swedish user interface; English fallback for other system languages
- Clear, maintainable code and comprehensive automated tests

---

## Core Principles

TrackAtlas is built around the following principles:

- **Privacy by design**
- **Encryption by default**
- **Local-first architecture**
- **Activity-agnostic design**
- **Immutable original track data**
- **Editable user-managed metadata**
- **Responsive usability on desktop and mobile** (validation incomplete)
- **Responsive design**
- **Meaningful and comprehensive testing**
- **No telemetry**

---

## Planned Features

### Initial scope

- Home Assistant custom integration
- HACS-compatible project structure
- UI-based configuration
- Encrypted local database
- GPX, TCX and FIT import, including mixed ZIP archives
- FIT temperature charts and activity timing based on recorded timer events
- Activity list and activity detail views
- Editable metadata:
  - name
  - notes
  - rating
  - tags
  - categories
  - equipment
  - favorite status
- User-defined categories
- User-defined equipment
- Interactive map view
- Heatmap view
- Date-based filtering:
  - day
  - week
  - month
  - year
  - custom date range
- Filtering by:
  - category
  - equipment
  - tags
  - rating
  - favorite status
- Basic activity and equipment statistics
- Mobile-friendly and desktop-friendly UI

### Planned later

- Garmin integration
- Strava integration
- Import rules and automatic classification
- Explored vs unexplored roads
- Map matching
- Exploration statistics
- Route planning
- Waypoints and location notes
- Attachments or photos

---

## Activity Model

TrackAtlas separates activity data into three conceptual layers:

### 1. Original source data
This is the immutable imported activity data, such as:

- original GPX file content
- recorded coordinates
- timestamps
- elevations
- source information

This source data is treated as read-only after import.

### 2. Editable metadata
This is user-managed data that can be changed after import, such as:

- activity name
- notes
- rating
- categories
- equipment
- tags
- favorite status

### 3. Derived data
This is generated from source data and metadata, such as:

- distance
- duration
- heatmap information
- statistics
- explored-area calculations
- future matched road data

---

## Privacy and Security

TrackAtlas handles sensitive personal movement history.

Location history may reveal:

- home location
- daily routines
- frequently visited places
- travel patterns
- likely periods when a user is away from home

For this reason, privacy and security are fundamental requirements of the project.

Design goals include:

- encryption of persisted sensitive user data
- secure handling of imported files
- no telemetry or analytics
- minimal exposure of sensitive data through Home Assistant entities, logs, or diagnostics
- preference for local processing over cloud-based processing

See [SECURITY.md](SECURITY.md) for security expectations and reporting instructions.

---

## Portable vault backup and restore

This workflow is available for **synthetic testing only**. The maintainer
reported a successful transfer between two HAOS installations; the full
cross-installation acceptance procedure and supported-device validation remain
open. See [development progress](docs/PROGRESS.md). Install the same test
version on both installations before testing.

1. Unlock the source vault. Under integration settings, open **Backup and
   restore**, choose **Export backup**, and enter the source vault passphrase.
   The progress bar shows snapshot creation, completed verification checks and
   download as separate phases; each percentage applies only to its phase.
   Verification advances by completed checks, not continuously within each
   check. Where supported, choose a destination before creation and the dialog
   closes after the browser confirms the file was saved. Otherwise the normal
   download starts and the dialog stays open; check the browser to confirm the
   save. Keep the encrypted file and its passphrase separately.
   The suggested filename is `YYYY-MM-DD_trackatlas_backup.db`, using the
   browser's local date. Direct API downloads use Home Assistant's local date.
2. Sign in to the destination Home Assistant account and install TrackAtlas.
   Choose **Restore backup** on the vault screen, or use the settings section.
   Select the file and enter the passphrase used when it was exported. The
   destination account can have a different HA user ID.
   Restore shows separate progress for receiving, checking, copying and
   preparing the vault. Each percentage applies only to its phase; check and
   preparation percentages count completed checks or steps, not elapsed time.
   Upload finalization and publication are indeterminate.
3. If a vault already exists, first save a separate backup of it and explicitly
   confirm replacement. Restore does not merge vaults. Once restored, unlock
   the vault with the backup's passphrase.

The experimental implementation has no fixed application-level backup size
limit. Supported browsers can stream directly to a selected file; the fallback
uses a browser Blob and may need memory proportional to the backup size.
Browser support, permissions, memory and storage can limit downloads; a
file picker may be unavailable on local HTTP or in embedded Home Assistant.
If an exposed picker is denied, the export reports an error instead of
claiming a save. The server needs enough free disk
space for encrypted temporary copies, the restored vault and any retained
previous vault. Without a configured recovery key or usable backup, a lost
passphrase cannot be recovered. Changing a vault's passphrase does not change
older backups. External map/road-service consent is
cleared during restore and may also be cleared if replacement fails.

**Experimental recovery key:** Use only a disposable vault with synthetic data.
Independent security review and HAOS validation are incomplete. In an unlocked
vault, open **General settings → Create recovery key**, save the displayed key
securely, confirm that it was saved and enter the current passphrase. The
vault then locks. The action is hidden once a key is configured; it is not
automatically offered when creating a vault.

The key grants full access to the vault and must be kept separate from backups.
It can reset the passphrase from the locked screen, or restore a backup made
after key setup using **Restore with a recovery key** and a new passphrase.
Existing backups still require their original passphrase. Recovery-enabled
backups use a new single-file format that older TrackAtlas versions cannot
read. Setup retains an encrypted pre-migration archive which still opens with
the old passphrase and consumes disk space. Direct archive restoration requires
the archive's passphrase; it does not yet accept the recovery key. Recovery
keys cannot currently be rotated. If an operation reports an uncertain result,
preserve the key, backups and vault files and inspect the state before retrying.

An authenticated owner who has forgotten the passphrase can choose **Start
over with a new vault** on the locked screen and explicitly confirm. The old
encrypted vault is moved aside, not decrypted or merged, and still requires its
original passphrase. It consumes disk space and is not automatically restored
or deleted. Preserve an independent backup if available. This operation does
not recover the passphrase; protect your HA account because its owner can set
aside the vault without the vault passphrase.

**Archived vaults** is available on the locked/setup screen and under **Backup
and restore** when an owner has archives. Select an archive and enter its
original passphrase to restore it. Restoring replaces the current vault without
merging and retains it separately; keep an independent backup first. The
selected archive remains unchanged. An unlocked owner can explicitly delete
an archive under **Backup and restore**. Deleting it does not delete other
backups or guarantee physical erasure from the storage device.
An archive containing unexpected files or SQLite journal/WAL sidecars is
rejected rather than restored incompletely. Preserve all its files for
investigation; do not remove the sidecars to force a restore.

Replacement and starting over retain the previous encrypted vault under
`.storage/trackatlas_vaults/.trackatlas-recovery-<id>` (or
`.storage/.trackatlas-recovery-<id>` for a legacy vault). These archives are
not deleted automatically and consume storage. If deletion is interrupted, some
files may remain and require administrator investigation. A hard interruption can also
leave encrypted `.trackatlas-export-*`, `.trackatlas-upload-*` or
`.trackatlas-restore-*` directories. If restore reports an uncertain result or
the connection is lost, **do not retry blindly**: preserve the backup and
these directories and inspect the vault state before deciding how to proceed.

---

## Mobile and Responsive Design

TrackAtlas is intended to work well on:

- phones
- tablets
- laptops
- large desktop screens

Mobile support is a design requirement, not a verified compatibility claim.
Real-device and Companion App validation remains incomplete.

Core workflows should be usable on both small and large screens, including:

- browsing activities
- viewing maps and heatmaps
- filtering results
- importing activity files
- editing metadata

---

## Development Status

Core GPX and visualization workflows are implemented, while integrated security,
recovery, lifecycle, mobile, and release validation remain incomplete. Some
features in the roadmap are still planned or only partially implemented.

---

## Documentation

Project documentation may include:

- [AGENTS.md](AGENTS.md)
- [SECURITY.md](SECURITY.md)
- `docs/SPECIFICATION.md`
- `docs/ARCHITECTURE.md`
- `docs/TESTING.md`
- `docs/UI_GUIDELINES.md`
- `docs/ROADMAP.md`

These documents define the intended behavior, architecture, quality requirements, and security expectations of the project.

---

## Install

TrackAtlas is experimental; use an isolated Home Assistant installation and
synthetic activity data. No release has been published, and installation through
Marketplace has not yet been verified.

### Home Assistant Marketplace

1. As an administrator, open **Settings → Marketplace** and accept the
   first-use notice if prompted.
2. Use the button below, connect GitHub and confirm the custom repository if
   prompted, then install TrackAtlas.

   [![Open TrackAtlas in Home Assistant Marketplace](https://img.shields.io/badge/Open%20in-Home%20Assistant%20Marketplace-18BCF2?logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/hacs_repository/?owner=jvuotila&repository=https%3A%2F%2Fgithub.com%2Fjvuotila%2FTrackAtlas&category=integration)

3. Restart Home Assistant.
4. Open **Settings → Devices & services → Add integration**, select
   **TrackAtlas**, and confirm setup.
5. Open **TrackAtlas** in the sidebar and follow [vault setup](#vault-setup).

If the button does not work, choose **Settings → Marketplace → Add from
link** and enter `https://github.com/jvuotila/TrackAtlas`. If prompted, select
**Integration** as the type. Open the repository, install it, and continue
from step 3. Adding a custom repository requires a GitHub connection.
Marketplace installs the published repository, not uncommitted test changes.
For updates, use **Settings → Updates** and restart Home Assistant.

### Manual installation

1. Download the repository or the specific test package you intend to use.
2. Copy `custom_components/trackatlas` into the Home Assistant configuration
   directory's `custom_components` folder.
3. Restart Home Assistant and add **TrackAtlas** under **Settings → Devices &
   services → Add integration**.
4. Open **TrackAtlas** in the sidebar and follow [vault setup](#vault-setup).

No YAML configuration is required. The repository uses the HACS custom
integration layout; Home Assistant Core 2026.4.0 is the development baseline and
HACS minimum. See the [validation record](docs/PROGRESS.md) before choosing a
deployment.

### Vault setup

Each active Home Assistant user can open the TrackAtlas panel and set up
their own vault. Choose a test passphrase, confirm it, and select
**Create encrypted vault** while signed in to that account. HTTPS is the default. On a direct private-LAN HTTP
connection, the panel offers **Allow vault access over local HTTP** with a
warning. Confirming it lets you enter the passphrase. Anyone who can
intercept or alter that HTTP connection can capture your vault passphrase
or Home Assistant session. SQLCipher still encrypts the database on disk.
Avoid enabling this on a network you do not trust. The owner can select
**Require HTTPS again** to disable local HTTP and lock the vault. Unlock explicitly with the passphrase. The
vault locks after restart or according to its idle policy. The owner
binding and vault persist if the integration is removed. Copying or
retaining a passphrase is the owner's responsibility; TrackAtlas has no
password reset. For development testing, import synthetic GPX files through
the panel.

### Map detail

Under **Integration settings**, choose **Fast**, **Balanced**, or **High**
under **Map detail**. Fast draws fewer points, Balanced keeps the default
detail, and High keeps finer bends where the drawing budget allows. The
setting applies to Routes and Heatmap and saves per vault.

### Experimental local Finland map

See [route planning](docs/ROUTE_PLANNING.md), [HAOS hardware requirements (draft)](docs/HARDWARE_REQUIREMENTS.md) and [RP02.3b.1 setup](docs/VALHALLA_SETUP.md#rp023b1-experimental-finland-basemap).

### Optional local road matching

On Home Assistant OS, open **TrackAtlas → Integration settings → Local road
matching → Set up road matching** to choose countries and download the local
Valhalla app. The package supports Finland, Sweden, Norway and Estonia
for historical road matching. The planned Route Planner and its detailed
local map packages are limited to Finland; activity history remains
geography-independent.

Follow the [Valhalla installation guide](docs/VALHALLA_SETUP.md) to install or
update the app, change coverage, and verify your first match. After importing
new GPX files, choose **Match new filtered tracks** when you want to match
them. Routes without a reliable match use their recorded geometry.

---

## Contributing

See the [development commands](CONTRIBUTING.md#development-commands) to run the foundation checks.

Before contributing, please read:

- [AGENTS.md](AGENTS.md)
- [SECURITY.md](SECURITY.md)

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow.

---

## License

TrackAtlas is licensed under the PolyForm Noncommercial License 1.0.0.

Noncommercial use, modification, and redistribution are permitted under the full license terms. Commercial use is not licensed.

See [LICENSE](LICENSE) for details.

Copyright (c) 2026 Juho Vuotila.
