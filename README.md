# TrackAtlas

TrackAtlas is a privacy-first Home Assistant custom integration for importing, storing, visualizing, and exploring personal activity history through interactive maps, heatmaps, and statistics.

TrackAtlas is designed to be activity-agnostic. It is not limited to a single use case such as motorcycling, cycling, hiking, or paddling. Users define their own categories, equipment, tags, and metadata.

> [!WARNING]
> TrackAtlas is currently under active development. The M01 foundation preview
adds a sidebar panel and UI setup. The M02 vault is for synthetic
validation; TrackAtlas cannot accept or store activity data.
> Features described in this repository may be planned, partially implemented, or not yet available.
> Security, privacy, and maintainability are first-class requirements for the project.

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
- **Mobile-first usability**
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

Mobile support is a primary requirement, not an afterthought.

Core workflows should be usable on both small and large screens, including:

- browsing activities
- viewing maps and heatmaps
- filtering results
- importing activity files
- editing metadata

---

## Development Status

TrackAtlas is in an early stage.

At this stage, the repository is focused on:

- project structure
- architecture
- security requirements
- data model design
- testing strategy
- initial implementation planning

This repository may contain documentation and specifications before all features are implemented.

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
password reset. Activity import remains unavailable.

The repository uses the HACS custom integration layout. Home Assistant Core
2026.4.0 is the development baseline and HACS minimum. See the
[validation record](docs/PROGRESS.md) for what has actually been tested before
choosing a deployment. There is no published M01 release.

### Map detail

Under **Integration settings**, choose **Fast**, **Balanced**, or **High**
under **Map detail**. Fast draws fewer points, Balanced keeps the default
detail, and High keeps finer bends where the drawing budget allows. The
setting applies to Routes and Heatmap and saves per vault.

### Optional local road matching

Run [Valhalla](https://valhalla.github.io/valhalla/) with road data for your area
and make it reachable on IPv4 loopback from the Home Assistant process. Add
its port to Home Assistant's `configuration.yaml`, then restart Home Assistant.

```yaml
trackatlas:
  road_match_port: 8002
```

Open **Integration settings**, enable **Use road-matched geometry**, select a
travel profile, and choose **Match filtered tracks**. The batch uses the current
map filters and processes the loaded activities one at a time. TrackAtlas sends
coordinates in POST bodies only to `127.0.0.1` on the configured port. Configure
Valhalla and any local proxy to keep request bodies out of logs.

Accepted matches are stored as derived geometry in the encrypted vault and
used in both Routes and Heatmap. Unmatched stretches retain their recorded
geometry. Disabling the option displays the recorded tracks again. Imports,
exports, original GPX bytes, and GPX-derived activity metrics stay independent
of these display geometries. Use synthetic data for this development preview.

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
