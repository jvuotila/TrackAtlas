# TrackAtlas — architecture decision log

This log records decisions and evidence, not implementation progress. Read [SPECIFICATION.md](SPECIFICATION.md), [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md) and [ARCHITECTURE.md](ARCHITECTURE.md). Product requirements below summarize the agreed direction; technical proposals are not approved or verified merely by appearing here.

## Baseline requirements

| ID | Decision / requirement | Rationale |
| --- | --- | --- |
| D001 | Local-first HA custom integration, domain `trackatlas`; HACS-compatible layout | Fit the existing HA environment and avoid mandatory cloud accounts. |
| D002 | Mandatory encryption at rest for all private persisted data; no plaintext fallback | Location history can reveal private routines, home locations and periods of absence. |
| D003 | Alpha: one vault, explicitly selected active admin owner; manual unlock after restart, idle/manual locking | Minimize access scope and avoid stored usable unlocking secrets. |
| D004 | Original GPX bytes and recorded geometry immutable; editable metadata separate; derived data recalculable | Preserve data provenance and support flexible organization. |
| D005 | User-defined categories, equipment and tags; multi-association without double counting | Avoid activity-specific assumptions. |
| D006 | Dedicated map panel, no default external map requests; explicit opt-in basemap | Preserve privacy and avoid unsupported native map modifications. |
| D007 | Mobile-first, responsive desktop, EN/FI, HA light/dark theme, accessible controls | All users must be able to complete core flows on phones and larger screens. |
| D008 | Meaningful risk-based tests, real encryption tests and explicit validation evidence | Coverage percentages and mocks alone do not establish correctness or security. |
| D009 | Initial scope is GPX and personal history; defer additional providers, road discovery and planning | Deliver a manageable first version without speculative abstractions. |
| D010 | No automatic commits, pushes, releases or tags; preserve existing licensing and branding | Maintainer retains control of repository changes and distribution. |

## Pending technical decisions

| ID | Question | Candidate / direction | Required evidence before acceptance |
| --- | --- | --- | --- |
| P001 | HA minimum version and supported platforms | HA 2026.4+ proposed; amd64 and arm64 candidates | Reproducible installation and tests on each declared target, with exact versions and runtime. |
| P002 | Encrypted storage and native packaging | SQLCipher or equivalent maintained implementation | Real encrypted read/write/reopen, wrong-key rejection, journal/temp protection, dependency installation on HA targets, license review. |
| P003 | Passphrase handling and lock implementation | Documented library KDF/key interface; in-memory unlocking material | Reviewed configuration, attempt limits, no persisted usable key, concurrency and lock tests. |
| P004 | Authenticated API and upload transport | Supported HA HTTP/WebSocket mechanisms | Owner identity verified server-side; bounded requests, no plaintext upload spooling, lock race tests. |
| P005 | Frontend implementation and build | TypeScript or modern JS; Lit if justified | Working custom panel, packaged local assets, maintainability and responsive tests. |
| P006 | Map engine | MapLibre GL JS or supported HA extension point | Local blank map, heatmap capability, mobile touch, licensing, bundle/performance checks; no private HA frontend hooks. |
| P007 | GPX parser, size and point limits | Hardened maintained parser, bounded imports | Malformed XML and resource-limit tests, reliable timestamps/segments, documented safe limits. |
| P008 | Database schema, migrations and backup | Small relational schema, transactions and explicit migration versions | Integrity/rollback, encrypted backup/restore and migration tests. |
| P009 | Heatmap implementation | Distance-based samples; 25 m candidate spacing | Deterministic output, no stationary oversampling or segment bridging, measured rendering performance. |
| P010 | Exact tooling and CI | pytest, HA test utilities, frontend tests, browser runner candidates | Compatible dependency versions, reproducible commands, meaningful passing checks. |

All pending entries are unverified at initialization. Do not select a candidate simply to avoid investigating an alternative. A failed gate is a blocker, not permission to reduce privacy or security.

## Decision record template

Add entries when decisions are made; avoid duplicating routine implementation notes.

### ADR-NNN — Short title

- Date:
- Status: Proposed / Accepted / Rejected / Superseded
- Context and requirement:
- Alternatives considered:
- Decision and rationale:
- Privacy, security, compatibility, licensing and maintenance impact:
- Evidence: commands, test results, references and environments actually verified
- Limitations and follow-up:
- Maintainer approval (where required):

Never include real activity data, credentials or sensitive diagnostics in this log.
