# Contributing to TrackAtlas

Thank you for your interest in TrackAtlas, a privacy-first Home Assistant custom integration for personal activity history.

TrackAtlas is in early development. Contributions should prioritize security, privacy, readability, maintainability, and a high-quality mobile and desktop experience.

## Before contributing

Read [AGENTS.md](AGENTS.md), [SECURITY.md](SECURITY.md), [LICENSE](LICENSE), [the architecture](docs/ARCHITECTURE.md), and [the roadmap](docs/ROADMAP.md). Consult the specification and other project documentation when available.

TrackAtlas is source-available under the PolyForm Noncommercial License 1.0.0. Contributions and redistribution must comply with the applicable license terms. Do not contribute code or assets you are not entitled to submit. Preserve required third-party notices and identify any new dependencies and their licenses. Ask the maintainer before introducing a dependency with unclear licensing or distribution compatibility.

## Issues and feature proposals

Check existing issues before opening a new one. Describe the problem, expected behavior, relevant environment, and reproduction steps. Feature proposals should explain the user need, intended scope, privacy impact, and potential alternatives.

Do not include real GPX files, personal coordinates, activity timestamps, credentials, database files, backups, or unredacted diagnostics. Use synthetic fixtures. Report vulnerabilities privately as described in SECURITY.md, not through public issues.

## Development workflow

1. Discuss significant changes with the maintainer before implementation.
2. Create a focused branch from the current development branch.
3. Read the relevant code and documentation before making changes.
4. Implement the smallest maintainable solution that meets the agreed requirements.
5. Add or update meaningful tests and documentation.
6. Run the relevant tests, linters, and build checks.
7. Open a pull request describing the change, validation, and remaining limitations.

Use descriptive commit messages. Keep unrelated refactoring, formatting, and feature work out of the same change. Do not publish a release or create a release tag without explicit maintainer approval.

## Code and architecture

Follow AGENTS.md. Prefer clear names, explicit control flow, and comments explaining non-obvious decisions. Avoid speculative abstractions and unnecessary dependencies. Use supported Home Assistant APIs and never block its event loop.

Keep TrackAtlas activity-agnostic. User-defined categories, equipment, and tags must not introduce hardcoded assumptions about a sport or vehicle. Original imported track data is immutable; user-managed metadata is editable.

Changes affecting encryption, authorization, data storage, migrations, imports, exports, or external services require particular care. Never introduce plaintext persistence of sensitive data, even temporarily. If a security requirement cannot be satisfied, stop that part of the implementation and report the blocker.

## Testing

Tests must protect against meaningful risks rather than merely increase coverage. Explain the behavior or regression being protected when it is not obvious from the test name and assertions.

Use synthetic activity files with realistic edge cases. Test observable behavior, failure paths, data integrity, and Home Assistant lifecycle behavior where relevant. Security tests must exercise the actual selected encryption and authorization mechanisms, not only mocks. Add regression tests for fixed defects.

For frontend changes, validate narrow and wide layouts, portrait and landscape where relevant, touch and keyboard use, and both Home Assistant themes. Distinguish browser emulation from actual Companion App or device testing.

Use the repository's documented test and build commands once established. Do not claim checks passed if they were not run. Do not disable failing tests or weaken assertions merely to obtain a passing build.

## Pull request checklist

- [ ] Scope is focused and requirements are satisfied.
- [ ] Code follows AGENTS.md and is understandable to human maintainers.
- [ ] Relevant tests cover success, failure, and regression cases.
- [ ] Relevant checks were run and results are reported.
- [ ] Privacy, security, and authorization implications were reviewed.
- [ ] Mobile and desktop behavior was validated for UI changes.
- [ ] Migrations and backward compatibility were considered.
- [ ] Documentation and dependency notices were updated where necessary.
- [ ] No sensitive data, secrets, or private files are included.
- [ ] Known limitations and unverified behavior are explicitly reported.

AI-assisted contributions are welcome under the same quality requirements. The contributor remains responsible for reviewing, understanding, and validating the submitted code.
