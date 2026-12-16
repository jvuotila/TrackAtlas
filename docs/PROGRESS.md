# TrackAtlas — development progress

**Target:** `0.1.0-alpha.1`  
**Initial status:** documentation and project bootstrap; implementation and technical validation not yet evidenced.  
**Last updated:** 2026-12-16

This file is the handover between development sessions (human, Codex or other coding agents). Keep it short, factual and current. Read the relevant requirements before starting a task; this file does not replace them.

## Starting point

The repository was inspected on the default branch during planning. README.md, AGENTS.md, SECURITY.md, CONTRIBUTING.md, docs/ARCHITECTURE.md and docs/ROADMAP.md were available. The maintainer reported that the two brand PNGs and LICENSE were present. The integration manifest was not found. The six new planning documents are provided for the maintainer to add; their presence on GitHub has not been verified.

### Bootstrap blockers / checks

- [ ] Verify AGENTS.md is complete and concise. The fetched version ended in section 14 at `- Maintain a`; important testing and workflow sections were missing. Retain the mandatory readability, privacy, security and mobile rules when repairing it; move detailed requirements to dedicated docs.
- [ ] Confirm LICENSE and docs/POLYFORM-NONCOMMERCIAL-1.0.0.md are committed on the intended branch. Both previously returned 404 when fetched. Preserve the maintainer's license choice and full standard terms; do not change licensing autonomously.
- [ ] Add the new documentation and verify all relative references resolve.
- [ ] Verify brand/icon.png and brand/icon@2x.png exist under custom_components/trackatlas/ with their intended dimensions.

## Milestones

| ID | Scope | Initial status |
| --- | --- | --- |
| M01 | Project foundation, minimal HA integration/panel, CI and feasibility spikes | Ready to start after bootstrap checks |
| M02 | Verified encrypted storage, key lifecycle and owner authorization | Not started |
| M03 | Domain model, encrypted schema, transactions and migration | Not started |
| M04 | GPX parsing/import, duplicates, metrics and original export | Not started |
| M05 | Activity metadata and classifications, edit/delete, filters | Not started |
| M06 | Responsive frontend, activity workflows and localization | Not started |
| M07 | Maps, heatmaps and shared filter state | Not started |
| M08 | Statistics and equipment/category summaries | Not started |
| M09 | Integrated security, lifecycle, recovery, mobile and release validation | Not started |

Each milestone includes relevant tests and documentation. No sensitive real activity data before the security gate in SECURITY_ARCHITECTURE.md is satisfied. No release without maintainer authorization and completed acceptance checks.

## Next assignment: M01 — project foundation

1. Inspect and repair the repository bootstrap issues above, without inventing license terms or weakening requirements.
2. Implement the smallest functional HA custom integration and panel proof of concept, config flow, setup/unload lifecycle, translations and HACS-compatible structure.
3. Set up reproducible development commands, test environment and CI checks. Add meaningful foundation tests.
4. Investigate encrypted storage and frontend/map feasibility using synthetic data only. Document actual results and blockers in DECISIONS.md and SECURITY_ARCHITECTURE.md. Do not implement plaintext storage or claim target HA compatibility based on local tests alone.
5. Update this file with the outcome and stop at the milestone boundary. If a security feasibility gate remains unresolved, do not mark it passed or advance to storing private activity data.

## Session handover template

### Session — YYYY-MM-DD / milestone

- Task and scope:
- Implemented and changed files:
- Decisions (link to DECISIONS.md entries):
- Validation commands, environment and actual results:
- Unrun checks and blockers:
- Security/privacy or compatibility implications:
- Next recommended task:

## Validation record

No implementation tests or HA installation checks have been executed as part of drafting this documentation. No encryption library or map engine has been verified. No release has been authorized. Replace this initial record with actual evidence as work proceeds.
