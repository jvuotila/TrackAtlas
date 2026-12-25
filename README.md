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
- Manual GPX import
- Bulk GPX import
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

- FIT and TCX support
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

## Installation

For development testing, copy the `custom_components/trackatlas` directory
into the `custom_components` folder of an isolated Home Assistant config.
Restart Home Assistant. As an administrator, go to **Settings → Devices &
services → Add integration → TrackAtlas**, confirm the setup, and open
**TrackAtlas** in the sidebar. The standard setup requires no YAML configuration.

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

The repository uses the HACS custom integration layout. Home Assistant Core
2026.4.0 is the development baseline and HACS minimum. See the
[validation record](docs/PROGRESS.md) for what has actually been tested before
choosing a deployment. No release has been published.

### Map detail

Under **Integration settings**, choose **Fast**, **Balanced**, or **High**
under **Map detail**. Fast draws fewer points, Balanced keeps the default
detail, and High keeps finer bends where the drawing budget allows. The
setting applies to Routes and Heatmap and saves per vault.

### Optional local road matching

On Home Assistant OS, open **TrackAtlas → Integration settings → Local road
matching → Set up road matching** to choose countries and download the local
Valhalla app. The package supports Finland, Sweden, Norway and Estonia.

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
