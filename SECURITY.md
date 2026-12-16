# SECURITY.md

# TrackAtlas Security Policy

TrackAtlas is a privacy-first Home Assistant custom integration for importing, storing, visualizing, and exploring personal activity history.

This project is intended to handle highly sensitive personal location history. Security and privacy are therefore core project requirements.

---

## Supported Versions

TrackAtlas is currently under active development.

Security fixes are expected to be applied to the most recent development line. Support policy for stable releases will be defined once the project reaches a stable release process.

At this stage:

| Version | Supported |
| ------- | --------- |
| main / latest development version | Yes |
| older unpublished development snapshots | No formal support guarantee |

---

## Reporting a Vulnerability

If you discover a security vulnerability, please do **not** open a public issue with sensitive exploit details.

Instead, report it privately to the maintainer.

Until a dedicated security contact address is published, please use GitHub private reporting if available for the repository. If private reporting is not available yet, contact the maintainer through a private channel and avoid disclosing sensitive details publicly.

When reporting a vulnerability, please include:

- a clear description of the issue
- affected version or commit
- reproduction steps if possible
- expected behavior
- actual behavior
- impact assessment
- any proof of concept or logs that are safe to share

Please avoid including unnecessary personal data, real route files, or unredacted location history in reports.

---

## What to Report

Examples of security issues that should be reported include:

- exposure of route or location history
- plaintext storage of sensitive activity data
- improper encryption or key handling
- access control or authorization issues
- API endpoints exposing private activity data
- sensitive data leakage through logs, diagnostics, or entities
- XSS or script injection vulnerabilities
- unsafe import handling of GPX or other file formats
- path traversal or arbitrary file access
- insecure external provider token handling
- deletion or export behavior that exposes data unexpectedly
- browser-side persistence of decrypted sensitive data
- backup or migration processes leaking sensitive information

If in doubt, report it.

---

## Security Principles

TrackAtlas is expected to follow these security principles:

- **Privacy by design**
- **Encryption by default**
- **Secure by default**
- **Local-first architecture**
- **Least privilege**
- **No telemetry**
- **Explicit user control over data**
- **Defense against accidental data leakage**
- **Human-reviewable implementation**

Security shortcuts must not be accepted merely to speed up development.

---

## Sensitive Data

TrackAtlas is intended to treat the following as sensitive data:

- GPS coordinates
- route geometry
- imported activity files such as GPX
- timestamps
- start and end locations
- notes tied to activities
- ratings, categories, tags, and equipment when associated with movement history
- statistics derived from personal activity history
- explored or unexplored road information
- map markers and saved place notes
- provider tokens and authentication credentials
- encryption keys, passphrases, and related secrets

Derived data may still be sensitive even if it does not contain the original imported file.

---

## Encryption Expectations

The design goal for TrackAtlas is that sensitive persisted user data must be encrypted.

This includes, where applicable:

- original imported activity files
- parsed activity records
- user-managed metadata
- derived statistics
- spatial indexes and derived geospatial data
- sensitive caches
- migration artifacts
- database journals or related persistence artifacts when relevant

The project must not intentionally introduce a plaintext persistence mode for sensitive location history as a convenience shortcut.

If encryption is not yet implemented in an early development snapshot, this must be treated as an incomplete state rather than an acceptable final design.

---

## Key Management Expectations

The project is expected to follow secure key-handling practices, including:

- do not hardcode secrets
- do not store raw encryption keys next to the encrypted database
- do not log secrets
- keep decrypted secrets in memory only as long as reasonably necessary
- design database locking and unlocking deliberately
- document the limits of protection provided by the chosen architecture

TrackAtlas should not claim protections that are not actually provided.

For example, encryption at rest does not fully protect data if an attacker already has control over a running system with an unlocked database.

---

## Logging and Diagnostics

TrackAtlas should avoid leaking sensitive data into:

- Home Assistant logs
- debug logs
- diagnostics exports
- Home Assistant entities or attributes
- Home Assistant Recorder
- event payloads
- frontend storage
- temporary files
- backup artifacts

Examples of data that must not be logged unnecessarily include:

- raw GPX contents
- full coordinate sequences
- exact route history
- provider tokens
- encryption secrets
- personally revealing combined location and timestamp data

If extra debugging is needed during development, such logging should be deliberate, temporary, and clearly controlled.

---

## External Services

TrackAtlas is intended to be local-first.

If external services are introduced, such as map tile providers or activity providers like Garmin or Strava, the integration should:

- use them only when needed
- isolate them from core local storage logic
- request only the necessary permissions
- clearly communicate what data is sent externally
- avoid sending personal route history unless explicitly required and knowingly configured by the user
- respect provider API terms and deletion requirements

Core functionality should not depend on mandatory cloud services.

---

## Secure Import Handling

Imported activity files must be treated as untrusted input.

The implementation should safely handle:

- malformed files
- oversized files
- missing timestamps
- missing elevation data
- invalid coordinate ranges
- multiple segments or tracks
- invalid XML structures
- attempts to consume excessive resources

Validation should be strict enough to protect the system while still allowing understandable error messages.

---

## Data Ownership and User Rights

TrackAtlas is intended to give users control over their own data.

Users should be able to:

- import their own activity history
- edit their own metadata
- export their own data
- delete their own data

Destructive actions should be explicit and predictable.

---

## Security Review Scope

Changes that affect any of the following areas should receive extra scrutiny:

- encryption or database architecture
- key handling
- authentication or authorization
- import or export flows
- logging and diagnostics
- provider integrations
- map rendering of sensitive data
- caching or persistence changes
- migration logic
- frontend storage behavior

Security-sensitive changes should also include or update relevant tests.

---

## Disclosure Process

The general intended process for security issues is:

1. Vulnerability is reported privately.
2. Maintainer acknowledges the report.
3. Issue is investigated and reproduced.
4. A fix is prepared.
5. The fix is validated.
6. The fix is released or merged.
7. Public disclosure is made at an appropriate time with suitable detail.

Response times are best effort at this stage of the project.

---

## Limitations

Like any self-hosted software, TrackAtlas cannot guarantee protection against every threat model.

Examples of important limitations:

- An unlocked database cannot be assumed safe from an attacker with control of the running host.
- External map providers may still learn which map tiles are requested.
- Backups must be handled carefully.
- Security depends partly on the security of the Home Assistant environment itself.

Security claims should always be proportional to what the implementation actually provides.

---

## Contact and Updates

Security expectations may evolve as the project matures.

This document should be updated when significant security-related architecture, release policy, or reporting channels change.
