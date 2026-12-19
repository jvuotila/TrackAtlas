# TrackAtlas contributor and Codex guide

TrackAtlas is a privacy-first Home Assistant custom integration for personal
activity maps. Keep it local-first, activity-agnostic, and usable on phones and
desktops. The repository is the handoff between independent conversations.

## Start a task

1. Check the checkout, branch, and working tree. Preserve unrelated work.
2. Read [PROGRESS.md](docs/PROGRESS.md) for current scope, verification, and
   open work. Confirm the relevant behavior in source and tests.
3. Read only the documentation relevant to the task. Use the table below to
   find it. Older decisions and proposed designs can describe earlier states.
   Resolve conflicts with current code, accepted decisions, and the maintainer.
   Never weaken a security requirement to resolve a conflict.

| Task | Read as needed |
| --- | --- |
| Product behavior or scope | Relevant sections of [Specification](docs/SPECIFICATION.md) and [Roadmap](docs/ROADMAP.md) |
| Architecture or persistent behavior | Relevant entries in [Decisions](docs/DECISIONS.md). [Architecture](docs/ARCHITECTURE.md) contains design proposals. |
| Vault, authentication, transport, storage, backup, or external services | Relevant [Security architecture](docs/SECURITY_ARCHITECTURE.md) requirements and decisions. Use [SECURITY.md](SECURITY.md) for disclosure. |
| Panel or map UX | [UI guidelines](docs/UI_GUIDELINES.md) and the related decisions |
| Tests, HA OS validation, or release | [Development commands](CONTRIBUTING.md#development-commands), relevant [Testing](docs/TESTING.md) sections, and [Acceptance](docs/ACCEPTANCE.md) for release gates |

## Find the implementation

- `custom_components/trackatlas/__init__.py` registers the supported HA setup,
  HTTP views, and packaged panel. `vault_api.py` validates authenticated HTTP
  requests. `vault.py` owns per-user state, authorization, locking, and operations.
- `storage.py` and `activity_schema.py` handle encrypted persistence and
  migrations. `gpx.py`, `activity_metrics.py`, `gpx_fingerprint.py`,
  `classifications.py`, and `activity_query.py` implement activity behavior.
- `frontend/panel.js` is the shipped custom element and contains panel
  translations. `frontend/activity-map.js`, `activity_query.py`, `heatmap.py`,
  and `road_matching.py` implement map display and geometry.
- `tests/` includes real HA and SQLCipher tests plus a Playwright panel harness.
  `experiments/` contains standalone probes. CI is in
  [validate.yml](.github/workflows/validate.yml).

## Non-negotiable invariants

- Use synthetic activity data only. Keep real GPX, private coordinates, session
  tokens, passphrases, keys, vault files, backups, and private diagnostics out of
  fixtures, screenshots, logs, commits, and CI artifacts.
- Encrypt all persisted private data, including derived geometry and temporary
  database artifacts. Use the established SQLCipher binding. Fail closed on
  missing dependencies, invalid credentials, or corrupt or unsupported vaults.
  Never recreate a vault implicitly, persist unlocking material, or stage
  plaintext uploads or backups.
- One administrator installs the integration. Each eligible active HA account
  owns its separate vault. Derive identity from HA authentication. Check owner,
  transport, and lock state on the server for private operations. Clear private
  browser and runtime data on lock. Keep it out of persisted browser storage,
  HA entities, Recorder, events, and diagnostics.
- Keep original GPX bytes, recorded timestamps, and coordinates immutable.
  Keep metadata and derived results separate. Preserve GPX segment boundaries,
  handle unknown values explicitly, and use transactional migrations and
  writes. Explicit owner export and confirmed deletion have their own flows.
- Keep default operation local and telemetry-free. Respect OSM consent and the
  configured loopback-only road matching boundary. Never send route geometry
  or metadata to the tile provider. Keep external data and uploads bounded.
- Use supported HA APIs and run blocking storage, parsing, and spatial work
  off the event loop. Preserve lifecycle cleanup and compatibility with
  existing vaults. Keep English and Finnish UI, keyboard and touch interaction,
  and HA light/dark behavior in scope for applicable changes.

## Finish and hand off

- Make the smallest maintainable change. Reuse existing code where it fits.
  Add meaningful regression coverage and run relevant checks. Report exact
  verification scope, including the distinction between local tests, CI,
  browser simulation, and actual HA OS or real-device testing.
- After substantial work, update the affected status and next steps in
  [PROGRESS.md](docs/PROGRESS.md). Add or supersede an entry in
  [DECISIONS.md](docs/DECISIONS.md) only for a durable decision and its rationale.
  Keep task context, known blockers, and verification evidence in the repo.
  Use Git and PRs for change history. Avoid copying code or conversation
  transcripts into docs.
- Preserve the existing branding, PolyForm Noncommercial license, and required
  notices. Review licenses for new dependencies. Commit, push, merge, or tag
  only when explicitly authorized by the maintainer.
