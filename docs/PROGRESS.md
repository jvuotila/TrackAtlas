# TrackAtlas — development progress

**Target:** `v0.1.0-alpha.1`
**Last updated:** 2026-12-16
**Current milestone:** M01 merged and maintainer smoke-tested. M02 SQLCipher deployment testing started.

This file is the handover between development sessions. Read the relevant
requirements and decision records before starting work.

| ID | Scope | Status |
| --- | --- | --- |
| M01 | Project foundation, minimal HA integration/panel, CI and feasibility spikes | Merged ([PR #1](https://github.com/jvuotila/TrackAtlas/pull/1)); maintainer verified the sidebar |
| M02 | Verified encrypted storage, key lifecycle and owner authorization | Synthetic deployment probe ready; HA OS result pending |
| M03 | Domain model, encrypted schema, transactions and migration | Not started |
| M04 | GPX parsing/import, duplicates, metrics and original export | Not started |
| M05 | Activity metadata and classifications, edit/delete, filters | Not started |
| M06 | Responsive frontend, activity workflows and localization | Not started |
| M07 | Maps, heatmaps and shared filter state | Not started |
| M08 | Statistics and equipment/category summaries | Not started |
| M09 | Integrated security, lifecycle, recovery, mobile and release validation | Not started |

### Session — 2026-12-16 / M01

- **Task and scope:** Implement the foundation only for the alpha release target.
- **Implemented:** Single-entry UI installation, sidebar registration and
  lifecycle, authenticated admin-only status, EN/FI config and panel strings,
  HACS layout, locked development environments, and GitHub Actions validation.
  Confirmed AGENTS.md is complete and verified the committed 256 and 512 px
  brand PNGs. Corrected the case of the full license link and included the
  existing copyright notice and license URL in the installed component.
  Verified repository-relative documentation links.
- **Decisions:** ADR-011 to ADR-014 in [DECISIONS.md](DECISIONS.md).
- **Validation:** macOS ARM64, Python 3.14.2, Core 2026.4.0, HA frontend
  20260325.5, Node 24.22.3 and uv 0.13.16.
  - `pytest tests/test_integration.py tests/test_package.py --cov=custom_components.trackatlas --cov-branch --cov-report=term-missing`:
    5 passed. The report showed 100% statement and branch coverage of the
    two foundation Python modules. Tests exercise UI config through HA
    HTTP, read-only and anonymous denial, duplicate setup, loaded/unloaded
    status, removal, local asset serving, both config languages and packaging.
  - Locked Python and Node dependency installs and workflow YAML parsing
    passed. `ruff check .`, `ruff format --check .`, `mypy`, `npm run check`,
    `npm run build` and `uv lock --check`: passed. The build checks the
    shipped JS syntax; there is no generated bundle.
  - Tagged Core 2026.4.0 Hassfest:
    `python -m script.hassfest --integration-path custom_components/trackatlas --core-path <core-root>`
    passed (1 integration, 0 invalid), using the 2026.4.0 validator and
    installed Core source. The offline HACS package test passed. HACS
    installation and listing validation were not performed.
  - `python experiments/sqlcipher_probe.py`: passed for SQLCipher 4.20.0
    Community (sqlcipher3 0.6.5); see ADR-012 for artifact and runtime limits.
  - Codex in-app browser, controlled HA host: verified Finnish dark rendering
    with no horizontal overflow at 320×568, 768×1024, and 1440×900, plus
    English loading and unavailable states. Visually observed the synthetic
    MapLibre route and heatmap on a blank background. The map guard saw no
    requests for map resources. See ADR-013.
- **Hosted validation:** [Actions on the merged PR head](https://github.com/jvuotila/TrackAtlas/actions/runs/49904782889)
  passed all 15 tests, including Playwright, plus Hassfest and the synthetic
  SQLCipher probe on Linux x86-64.
- **Maintainer install check:** On 2026-12-16 the maintainer reported that
  TrackAtlas was working in their Home Assistant instance. The supplied
  screenshot shows the selected sidebar item and “The TrackAtlas preview is
  ready,” confirming real HA frontend navigation and an authenticated
  status response. The Core/OS versions, CPU and install method were not
  supplied with this verification.
- **Open checks:** HACS installation, the HA OS platform matrix, real device
  coverage and the Companion App remain unverified. The maintainer's smoke
  test does not close the full A01 platform acceptance gate.
- **Security and compatibility:** M01 is a synthetic-only foundation and
  persists no activity data or unlocking secrets. Its standard HA config
  entry contains no settings that require migration. Core 2026.4.0 is a
  tested library baseline, not a deployment compatibility claim. No
  production storage or map engine is selected.
### Session — 2026-12-16 / M02 deployment probe

- **Task and scope:** Test SQLCipher on HA OS using synthetic data exclusively,
  before selecting a production storage backend.
- **Implemented:** [Standalone HA OS probe](../experiments/haos/README.md)
  with its own manifest. It uses HA's dependency loader and runs the existing
  encrypted journal and WAL checks in the executor. Temporary files are
  written on the configuration volume and cleaned up after normal exit.
- **Validation:** Downloaded the CPython 3.14 musllinux wheels for ARM64 and
  x86-64, verified both SHA-256 digests against PyPI, and checked their wheel
  tags and native ELF architectures. The standalone probe and a Core 2026.4.0
  startup check both passed on macOS ARM64 with the preinstalled 0.6.5 wheel.
  The startup check verified logging and removal of the temporary directory.
  This is packaging and harness evidence only.
- **Pending:** The maintainer will run the bundle in Home Assistant OS.
  Record OS and Supervisor versions and the probe's Core, Python, wheel tag,
  architecture and result. Record whether the dependency was freshly
  installed. HA OS compatibility and the private-data gate remain unverified.
- **Recommended next task:** Review the first HA OS result and reproduce on
  any other target architecture before selecting the storage backend. Owner
  authorization, key lifecycle, lock behavior and encrypted recovery still
  need design and verification. Use synthetic data until all gates in
  [SECURITY_ARCHITECTURE.md](SECURITY_ARCHITECTURE.md) are met.
